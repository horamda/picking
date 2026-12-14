from flask import Blueprint, g, request, jsonify, current_app
from sqlalchemy import inspect
from werkzeug.utils import secure_filename
from werkzeug.exceptions import ServiceUnavailable

from auth import auth_required, roles_required
from models import Article, UploadedFile, LogEntry
import json
from services.csv_import import import_articles_from_csv
from services.logistics_xlsx import import_logistics_xlsx
from services.file_storage import create_uploaded_file_record, mark_uploaded_file, uploaded_file_to_dict
from utils.db import db
from services.article_voice import fill_missing_voice, proposed_voice

articles_bp = Blueprint('articles', __name__)


@articles_bp.route('/voice-suggestions', methods=['GET'])
@roles_required('administrador', 'supervisor')
def voice_suggestions():
    """Use the existing signed CSV preview/apply flow; this request never writes."""
    import csv
    import io
    from flask import Response
    from services.voice_csv import export_voice_csv
    articles = Article.query.filter(Article.activo.is_(True)).order_by(Article.sku).all()
    pending = [a for a in articles if not (a.descripcion_voz or '').strip()]
    proposals = {a.sku: proposed_voice(a.descripcion) for a in pending}
    selected = [a for a in pending if proposals[a.sku]]
    if not selected:
        return Response(status=204, headers={'X-Voice-Skipped': str(len(pending))})
    rows = list(csv.reader(io.StringIO(export_voice_csv(selected).decode('utf-8-sig')), delimiter=';'))
    for row, article in zip(rows[1:], selected):
        row[2] = proposals[article.sku]
    output = io.StringIO(newline='')
    csv.writer(output, delimiter=';').writerows(rows)
    return Response(output.getvalue().encode('utf-8-sig'), content_type='text/csv; charset=utf-8',
                    headers={'X-Voice-Skipped': str(len(pending) - len(selected))})


@articles_bp.route('/voice-csv', methods=['GET', 'POST'])
@roles_required('administrador', 'supervisor')
def voice_csv():
    import csv
    from flask import Response
    from services.voice_csv import export_voice_csv, parse_voice_csv
    if request.method == 'GET':
        return Response(export_voice_csv(Article.query.order_by(Article.sku).all()),
                        content_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': 'attachment; filename=descripciones-voz.csv'})
    file = request.files.get('file')
    if not file:
        return jsonify(error='Seleccioná un archivo CSV.'), 400
    raw = file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        return jsonify(error='El archivo supera los 5 MB.'), 400
    try:
        items = parse_voice_csv(raw)
    except (ValueError, csv.Error) as exc:
        return jsonify(error=str(exc)), 422
    apply = request.form.get('apply') == '1'
    query = Article.query.filter(Article.sku.in_([i['sku'] for i in items])).order_by(Article.sku)
    if apply:
        query = query.with_for_update().populate_existing()
    articles = {a.sku: a for a in query.all()}
    changes = []
    for item in items:
        article = articles.get(item['sku'])
        if not article or (article.descripcion_voz or '') != item['previous']:
            db.session.rollback()
            return jsonify(error=f"Fila {item['row']}: código inexistente o voz modificada por otra persona. Volvé a exportar."), 409
        if item['value'] != item['previous']:
            changes.append(dict(sku=article.sku, before=item['previous'], after=item['value']))
    if apply:
        for change in changes:
            article = articles[change['sku']]
            article.descripcion_voz = change['after'] or None
            db.session.add(LogEntry(user_id=g.current_user.id, action='editar_descripcion_voz',
                                    entity='articulo', entity_id=article.id,
                                    details=json.dumps(dict(change, source='csv'), ensure_ascii=False)))
        db.session.commit()
    return jsonify(applied=apply, total=len(items), updated=len(changes),
                   unchanged=len(items) - len(changes), changes=changes)


def ensure_article_import_schema():
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    if 'articulos' not in tables or 'archivos_subidos' not in tables:
        raise ServiceUnavailable('Falta una migracion revisada para importar articulos.')


@articles_bp.route('', methods=['GET'])
@articles_bp.route('/', methods=['GET'])
@auth_required
def list_articles():
    filters = request.args
    try:
        page = max(int(filters.get('page', 1)), 1)
        per_page = min(max(int(filters.get('per_page', 50)), 1), 200)
    except ValueError:
        return jsonify({'error': 'Parametros de paginacion invalidos'}), 400

    query = Article.query
    if filters.get('activo') is not None:
        query = query.filter_by(activo=filters.get('activo') in ['1', 'true', 'True'])
    if filters.get('division'):
        query = query.filter(Article.division == filters.get('division'))
    if filters.get('q'):
        pattern = f"%{filters.get('q')}%"
        query = query.filter((Article.sku.like(pattern)) | (Article.descripcion.like(pattern)))

    pagination = query.order_by(Article.sku.asc()).paginate(page=page, per_page=per_page, error_out=False)
    items = [{
        'id': a.id,
        'sku': a.sku,
        'descripcion': a.descripcion,
        'descripcion_voz': a.descripcion_voz,
        'division': a.division,
        'calibre': a.calibre,
        'unidades_por_bulto': a.unidades_por_bulto,
        'bultos_por_pallet': a.bultos_por_pallet,
        'bultos_por_piso': a.bultos_por_piso,
        'pisos_por_pallet': a.pisos_por_pallet,
        'apilabilidad': float(a.apilabilidad) if a.apilabilidad is not None else None,
        'hl_por_bulto': float(a.hl_por_bulto) if a.hl_por_bulto is not None else None,
        'activo': a.activo,
    } for a in pagination.items]

    return jsonify({
        'items': items,
        'total': pagination.total,
        'page': pagination.page,
        'per_page': pagination.per_page,
        'pages': pagination.pages,
        'has_next': pagination.has_next,
        'has_prev': pagination.has_prev,
    })


@articles_bp.route('/voice-backup', methods=['GET'])
@roles_required('administrador', 'supervisor')
def voice_backup():
    from datetime import datetime, timezone
    rows = db.session.query(Article.sku, Article.descripcion_voz).filter(
        Article.descripcion_voz.isnot(None), Article.descripcion_voz != '').order_by(Article.sku).all()
    return jsonify(format='del-palacio-voice-backup', version=1,
                   exported_at=datetime.now(timezone.utc).isoformat(),
                   items=[dict(sku=sku, descripcion_voz=voice) for sku, voice in rows], total=len(rows))


@articles_bp.route('/<int:article_id>', methods=['GET'])
@roles_required('administrador', 'supervisor')
def article_detail(article_id):
    article = db.session.get(Article, article_id)
    if not article:
        return jsonify(error='Artículo no encontrado'), 404
    return jsonify(id=article.id, sku=article.sku, descripcion=article.descripcion,
                   descripcion_voz=article.descripcion_voz, datos_origen=article.datos_origen or {},
                   datos_logisticos=article.datos_logisticos or {})


@articles_bp.route('/import-logistics-xlsx', methods=['POST'])
@roles_required('administrador', 'supervisor')
def import_logistics():
    ensure_article_import_schema()
    file = request.files.get('file')
    if not file or not (file.filename or '').lower().endswith('.xlsx'):
        return jsonify(error='Seleccioná la plantilla de artículos en formato XLSX.'), 400
    raw = file.read(30 * 1024 * 1024 + 1)
    if len(raw) > 30 * 1024 * 1024:
        return jsonify(error='El archivo supera los 30 MB.'), 400
    apply = request.form.get('apply') == '1'
    try:
        result = import_logistics_xlsx(raw, apply=apply, user_id=g.current_user.id)
    except ValueError as exc:
        return jsonify(error=str(exc), applied=False), 422
    if apply and result.get('applied'):
        stored = create_uploaded_file_record(file_bytes=raw,
            filename=secure_filename(file.filename or 'datos-logisticos.xlsx'),
            original_filename=file.filename or 'datos-logisticos.xlsx',
            category='xlsx_articulos_logistica', content_type=file.mimetype)
        mark_uploaded_file(stored, 'procesado')
        db.session.add(stored); db.session.commit()
        result['uploaded_file_id'] = stored.id
    return jsonify(result), 200 if not result.get('errors') else 422


@articles_bp.route('/<int:article_id>/voice', methods=['PUT'])
@roles_required('administrador', 'supervisor')
def update_voice(article_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('descripcion_voz'), str):
        return jsonify(error='Ingresá una descripción para voz'), 400
    value = data['descripcion_voz'].strip()
    if len(value) > 255:
        return jsonify(error='La descripción admite hasta 255 caracteres'), 400
    article = Article.query.filter_by(id=article_id).with_for_update().first()
    if not article:
        return jsonify(error='Artículo no encontrado'), 404
    previous = article.descripcion_voz
    if data.get('previous', '') != (previous or ''):
        return jsonify(error='Otra persona modificó la descripción. Volvé a abrir el artículo.'), 409
    article.descripcion_voz = value or None
    db.session.add(LogEntry(user_id=g.current_user.id, action='editar_descripcion_voz',
                            entity='articulo', entity_id=article.id,
                            details=json.dumps({'before': previous, 'after': value}, ensure_ascii=False)))
    db.session.commit()
    return jsonify(descripcion_voz=article.descripcion_voz)


@articles_bp.route('', methods=['POST'])
@articles_bp.route('/', methods=['POST'])
@roles_required('administrador', 'supervisor')
def create_article():
    data = request.json or {}
    article = Article(
        sku=data.get('sku'),
        descripcion=data.get('descripcion'),
        division=data.get('division'),
        calibre=data.get('calibre'),
        unidades_por_bulto=data.get('unidades_por_bulto', 1),
        bultos_por_pallet=data.get('bultos_por_pallet', 1),
        bultos_por_piso=data.get('bultos_por_piso'),
        activo=data.get('activo', True)
    )
    db.session.add(article)
    fill_missing_voice(article)
    db.session.commit()
    return jsonify({'message': 'Articulo creado', 'id': article.id}), 201


@articles_bp.route('/import-csv', methods=['POST'])
@roles_required('administrador', 'supervisor')
def import_csv():
    ensure_article_import_schema()

    file = request.files.get('file')
    if not file:
        return jsonify({'error': 'No se recibio archivo CSV'}), 400

    mode = request.form.get('mode', request.args.get('mode', 'merge')).lower()
    if mode not in ['merge', 'replace']:
        return jsonify({'error': 'Modo invalido. Usar merge o replace'}), 400

    filename = secure_filename(file.filename or 'articulos.csv')
    if not filename.lower().endswith('.csv'):
        return jsonify({'error': 'El archivo debe ser CSV'}), 400

    try:
        file_bytes = file.read()
        if not file_bytes:
            return jsonify({'error': 'El archivo CSV esta vacio'}), 400

        uploaded_file = create_uploaded_file_record(
            file_bytes=file_bytes,
            filename=filename,
            original_filename=file.filename or filename,
            category='csv_articulos',
            content_type=file.mimetype,
        )
        db.session.add(uploaded_file)
        db.session.commit()
        uploaded_file_id = uploaded_file.id

        result = import_articles_from_csv(file_bytes, mode=mode)
        result['uploaded_file_id'] = uploaded_file_id
        if result.get('applied'):
            mark_uploaded_file(uploaded_file, 'procesado')
        else:
            first_error = (result.get('errors') or result.get('duplicates') or [{}])[0]
            mark_uploaded_file(uploaded_file, 'rechazado', first_error.get('error', 'CSV rechazado'))
        db.session.commit()
        status = 200 if result.get('applied') else 422
        return jsonify(result), status
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception('Error importando CSV de articulos')
        if 'uploaded_file_id' in locals() and uploaded_file_id:
            uploaded_file = db.session.get(UploadedFile, uploaded_file_id)
            if uploaded_file:
                mark_uploaded_file(uploaded_file, 'error', str(exc))
                db.session.commit()
        return jsonify({
            'applied': False,
            'error': 'Error interno importando CSV',
            'error_detail': str(exc),
            'errors': [{'row': None, 'error': f'Error interno del servidor: {str(exc)}'}],
            'duplicates': [],
            'created': 0, 'updated': 0, 'deleted': 0, 'unchanged': 0, 'inactive': 0,
        }), 500


@articles_bp.route('/import-diagnostics', methods=['GET'])
@roles_required('administrador', 'supervisor')
def import_diagnostics():
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    last_upload = (
        UploadedFile.query
        .filter_by(category='csv_articulos')
        .order_by(UploadedFile.id.desc())
        .first()
        if 'archivos_subidos' in tables else None
    )
    return jsonify({
        'database': {
            'dialect': db.engine.dialect.name,
            'driver': db.engine.driver,
            'is_postgresql': db.engine.dialect.name == 'postgresql',
        },
        'user': {
            'username': g.current_user.username,
            'role': g.current_user.role.name,
        },
        'schema': {
            'articulos_table': 'articulos' in tables,
            'archivos_subidos_table': 'archivos_subidos' in tables,
        },
        'article_count': Article.query.count() if 'articulos' in tables else 0,
        'last_csv_upload': uploaded_file_to_dict(last_upload) if last_upload else None,
    })


@articles_bp.route('/<int:article_id>/smart-pallet', methods=['GET','PUT','DELETE'])
@roles_required('administrador', 'supervisor')
def smart_pallet_profile(article_id):
    from services.smart_pallet_profile import KEY, normalize_profile
    query = Article.query.filter_by(id=article_id)
    if request.method != 'GET':
        query = query.with_for_update().populate_existing()
    article = query.first()
    if not article:
        return jsonify(error='Artículo no encontrado'),404
    metadata = dict(article.datos_logisticos or {})
    previous = metadata.get(KEY)
    if request.method == 'GET':
        return jsonify(profile=previous, sku=article.sku)
    data = request.get_json(silent=True)
    if not isinstance(data,dict) or 'previous' not in data:
        return jsonify(error='Falta versión anterior'),400
    if data['previous'] != previous:
        return jsonify(error='Perfil modificado; volver a cargar'),409
    reason = data.get('reason')
    if not isinstance(reason,str) or not reason.strip() or len(reason)>500:
        return jsonify(error='Ingresá un motivo de hasta 500 caracteres'),400
    try:
        if request.method == 'DELETE':
            if previous is None:
                return jsonify(error='Perfil inexistente'),404
            profile = normalize_profile(dict(previous,active=False))
        else:
            profile = normalize_profile(data.get('profile'))
    except ValueError as exc:
        return jsonify(error=str(exc)),422
    metadata[KEY] = profile
    article.datos_logisticos = metadata
    db.session.add(LogEntry(user_id=g.current_user.id,action='editar_perfil_smart_pallet',
        entity='articulo',entity_id=article.id,
        details=json.dumps(dict(before=previous,after=profile,reason=reason.strip()),ensure_ascii=False)))
    db.session.commit()
    return jsonify(profile=profile,sku=article.sku)
