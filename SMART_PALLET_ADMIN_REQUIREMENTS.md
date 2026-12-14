# Smart Pallet — administración web obligatoria

Requisito del usuario: todo parámetro operativo editable del nuevo motor debe tener administración web. Reutilizar maestros, roles, rutas y servicios existentes; no duplicar entidades. Este documento es un requisito de implementación, no una afirmación de que las pantallas existan.

## Alcance
- Artículos: dimensiones en mm, peso bruto, rotación horizontal, apoyo mínimo, carga superior admisible, altura y pisos máximos, aptitud de base, familia, estado de validación y fuente de medición. Revisar campos existentes antes de agregar.
- Familias y reglas direccionales de apilamiento: reutilizar familias, alias y reglas existentes; compatibilidad explícita, no inferir seguridad de una familia desconocida.
- Tarimas: dimensiones, tara, altura, límites de carga, superficie útil y estado.
- Camiones: reutilizar capacidades y configuraciones existentes; límites por vuelta, carga útil, altura, espacio reservado a retornables y excepciones autorizadas.
- Sucursal y modalidad: mezcla de canchas, tratamiento de unidades, compactación, límites y políticas FEFO; respetar reglas vigentes y permisos.
- Motor: estrategias habilitadas, presupuesto de cálculo, modo sombra, objetivos secundarios y versiones. Seguridad e integridad no son objetivos desactivables.
- Dispositivos (si se implementa): reutilizar diagnóstico, intervalos y umbrales de batería; no editar telemetría recibida.

## CRUD y controles
Crear, consultar, editar, desactivar/reactivar; eliminación física solo de registros sin referencias y cuando la política existente lo permita. Históricos, auditoría, resultados y mediciones no se editan mediante CRUD. Correcciones mediante registros versionados.
Validación servidor y cliente, unidades explícitas, valores desconocidos nulos, sin valores físicos inventados. No permitir activar datos no validados para planificación física. Requerir motivo y registrar usuario, fecha, antes/después. Control de concurrencia y permisos de servidor; no asumir aislamiento por sucursal existente.
Importación masiva con vista previa, errores por fila y confirmación; exportación. Conservar snapshots de configuración por planificación y no recalcular cargas liberadas.
## Entrega incremental
1. Inventariar modelos, pantallas y API existentes.
2. Diseñar cambios aditivos y pruebas de permisos, validación, auditoría, compatibilidad y rollback.
3. Implementar CRUD en rama experimental; migraciones solo tras revisión y aprobación específica, sobre base aislada.
4. Integrar motor en modo sombra y comparar con datos reales autorizados.
5. Activación productiva únicamente tras validación física y aprobación explícita.
