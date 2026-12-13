import { useEffect, useState } from 'react'
import api from '../api/axiosClient'

function BatteryHistory({ rows }) {
    const samples = rows.filter(row => Number.isFinite(Date.parse(row.at))).slice().sort((a,b) => Date.parse(a.at)-Date.parse(b.at))
    if (!samples.length) return <p className="text-sm">Sin muestras para graficar.</p>
    const start = Date.parse(samples[0].at), end = Date.parse(samples[samples.length-1].at)
    const x = row => 36 + (Date.parse(row.at)-start)/Math.max(1,end-start)*554
    const y = value => 125-value
    return <figure>
        <figcaption className="text-sm">Batería registrada (%) · muestras cargadas</figcaption>
        <svg viewBox="0 0 610 150" role="img" aria-label="Historial de batería del celular y auricular" className="w-full">
            {[0,25,50,75,100].map(n => <g key={n}><line x1="36" x2="590" y1={y(n)} y2={y(n)} stroke="currentColor" opacity=".15"/><text x="30" y={y(n)+4} textAnchor="end" fontSize="10" fill="currentColor">{n}%</text></g>)}
            {[['battery_percent','#16a34a'],['headset_battery_percent','#2563eb']].map(([key,color]) => <g key={key}>
                {samples.map((row,i) => Number.isFinite(row[key]) && row[key]>=0 && row[key]<=100 ? <circle key={i} cx={x(row)} cy={y(row[key])} r="3" fill={color}><title>{new Date(row.at).toLocaleString()} · {row[key]}%</title></circle> : null)}
            </g>)}
        </svg>
        <p className="text-xs">Verde: celular · Azul: auricular · Sin punto: dato desconocido.</p>
        <p className="text-xs">{new Date(start).toLocaleString()} — {new Date(end).toLocaleString()}</p>
    </figure>
}

export default function DeviceHealth() {
    const [report, setReport] = useState(null)
    const [error, setError] = useState(false)
    const [now, setNow] = useState(Date.now())
    const [warning, setWarning] = useState(20)
    const [critical, setCritical] = useState(10)
    const [staleSeconds, setStaleSeconds] = useState(120)
    const [editable, setEditable] = useState(false)
    const [settingsMessage, setSettingsMessage] = useState('')
    const [saving, setSaving] = useState(false)
    useEffect(() => {
        let active = true
        api.get('/load-control/device-health-settings', {timeout:10000}).then(({data}) => {
            if (active) {setWarning(data.warning); setCritical(data.critical); setStaleSeconds(data.stale_seconds); setEditable(data.editable)}
        }).catch(() => {if(active) setSettingsMessage('No se pudo consultar la configuración compartida.')})
        return () => {active=false}
    }, [])
    const saveSettings = async () => {
        setSaving(true)
        try {
            await api.put('/load-control/device-health-settings', {warning, critical, stale_seconds: staleSeconds}, {timeout:10000})
            setSettingsMessage('Configuración compartida guardada.')
        } catch {setSettingsMessage('No se pudo guardar la configuración.')}
        finally {setSaving(false)}
    }
    const [selected, setSelected] = useState('')
    const [days, setDays] = useState(7)
    const [archive, setArchive] = useState(null)
    const [archiveError, setArchiveError] = useState(false)
    const [archiveBusy, setArchiveBusy] = useState(false)
    const [archiveOpen, setArchiveOpen] = useState(false)
    const [archiveVersion, setArchiveVersion] = useState(0)
    useEffect(() => {
        if (!archiveOpen) return
        let active = true
        setArchive(null); setArchiveError(false); setArchiveBusy(true)
        api.get('/load-control/device-health-history', { params: { days, limit: 100 }, timeout: 10000 })
            .then(({data}) => { if (active) setArchive(data) })
            .catch(() => { if (active) setArchiveError(true) })
            .finally(() => { if (active) setArchiveBusy(false) })
        return () => { active = false }
    }, [days, archiveOpen, archiveVersion])
    const moreHistory = async () => {
        if (!archive?.next_before || archiveBusy) return
        const cursor = archive.next_before
        setArchiveBusy(true); setArchiveError(false)
        try {
            const {data} = await api.get('/load-control/device-health-history', { params: { days, limit: 100, before: cursor }, timeout: 10000 })
            setArchive(old => old?.next_before === cursor && old.days === days ? {...data, items: [...old.items, ...data.items]} : old)
        } catch { setArchiveError(true) }
        finally { setArchiveBusy(false) }
    }
    useEffect(() => {
        let active = true, pending = false
        const refresh = async () => {
            if (pending) return
            pending = true
            try {
                const { data } = await api.get('/load-control/device-health-history', { params: { days: 1, limit: 200 }, timeout: 10000 })
                if (active) { setReport(data); setError(false) }
            } catch { if (active) setError(true) }
            finally { pending = false; if (active) setNow(Date.now()) }
        }
        refresh()
        const timer = setInterval(refresh, 15000)
        return () => { active = false; clearInterval(timer) }
    }, [])
    const history = (report?.items || []).filter(row => row.event === 'device_health')
    const latest = [...new Map([...history].reverse().map(row => [row.installation_id || 'legacy:' + row.username, row])).values()]
    const archiveRows = archive?.items || []
    const archiveDevices = [...new Map([...archiveRows, ...latest].map(row => [row.installation_id || 'legacy:' + row.username, row])).values()]
    const visibleHistory = selected ? archiveRows.filter(row => (row.installation_id || 'legacy:' + row.username) === selected) : archiveRows
    const alerts = latest.flatMap(row => {
        const key = row.installation_id || 'legacy:' + row.username
        const name = row.username || 'Operario desconocido'
        if (now - Date.parse(row.at) > staleSeconds * 1000) return [{key:key+':stale', name, message:'Sin reporte reciente', severity:'warning'}]
        return [['Celular', row.battery_percent], ['Auricular', row.headset_battery_percent]].filter(([,value]) => Number.isFinite(value) && value < warning).map(([label,value]) => ({key:key+':'+label,name,message:label+' al '+value+'%',severity:value<critical?'critical':'warning'}))
    })
    const battery = value => value == null ? 'N/D' : value + '%' + (value < critical ? ' · Crítica' : value < warning ? ' · Baja' : '')
    return <section className="space-y-3 rounded-xl border p-4">
        <h2 className="text-lg font-semibold">Salud de dispositivos</h2>
        <p className="text-muted text-sm">Último reporte por instalación; versiones anteriores se agrupan por operario. Solo aplicación visible.</p>
        {error && <p role="alert">No se pudo actualizar. Los datos anteriores pueden estar desactualizados.</p>}
        {report && !report.enabled && <p>Telemetría deshabilitada en el servidor.</p>}
        <div className="flex flex-wrap gap-4 text-sm">
            <label>Advertencia (%) <input type="number" disabled={!editable || saving} min={critical} max="100" value={warning} onChange={e => setWarning(Math.max(critical, Math.min(100, Number(e.target.value))))}/></label>
            <label>Crítica (%) <input type="number" disabled={!editable || saving} min="0" max={warning} value={critical} onChange={e => setCritical(Math.max(0, Math.min(warning, Number(e.target.value))))}/></label>
        </div>
        <p className="text-muted text-xs">Umbrales compartidos. Solo administración puede guardarlos.</p>
        <label>Sin reporte (segundos) <input type="number" min="90" max="3600" disabled={!editable || saving} value={staleSeconds} onChange={e => setStaleSeconds(Math.max(90, Math.min(3600, Number(e.target.value))))}/></label>
        {editable && <button type="button" disabled={saving} onClick={saveSettings}>Guardar umbrales</button>}
        {settingsMessage && <p role="status">{settingsMessage}</p>}
        {!report && !error && <p>Cargando diagnóstico…</p>}
        {report && !latest.length && <p>Sin reportes recientes de salud.</p>}
        {report?.enabled && <section aria-label="Alertas de salud" className="space-y-2">
            <h3 className="font-semibold">Alertas activas ({alerts.length})</h3>
            {error && <p className="text-sm">Alertas calculadas con el último reporte disponible.</p>}
            {!alerts.length && <p className="text-sm">Sin alertas en los equipos reportados.</p>}
            {alerts.map(alert => <p key={alert.key} className={alert.severity==='critical'?'rounded border border-red-500 p-2':'rounded border border-amber-500 p-2'}>{alert.severity==='critical'?'Crítica':'Advertencia'} · {alert.name} · {alert.message}</p>)}
        </section>}
        <div className="grid gap-3 sm:grid-cols-2">
            {latest.map(row => <article key={row.installation_id || 'legacy:' + row.username} className="rounded-lg border p-3">
                <h3 className="font-semibold">{row.username || 'Operario desconocido'}</h3>
                <p className="text-muted text-xs">Equipo: {row.installation_id || 'Sin identificador'}</p>
                <p>{now - Date.parse(row.at) > staleSeconds * 1000 ? 'Sin reporte reciente' : 'Reporte reciente'}</p>
                <p>Celular: {battery(row.battery_percent)} {row.charging === true ? '· Cargando' : ''}</p>
                <p>Temperatura: {row.battery_temperature_tenths == null ? 'N/D' : row.battery_temperature_tenths / 10 + ' °C'}</p>
                <p>Audio Bluetooth: {row.bluetooth_audio_available == null ? 'N/D' : row.bluetooth_audio_available ? 'Disponible' : 'No detectado'}</p>
                <p>Auricular: {battery(row.headset_battery_percent)}</p>
                <p className="text-muted text-xs">{new Date(row.at).toLocaleString()}</p>
            </article>)}
        </div>
        <details onToggle={e => setArchiveOpen(e.currentTarget.open)}><summary>Historial de salud ({visibleHistory.length})</summary>
            <label>Período <select disabled={archiveBusy} value={days} onChange={e => setDays(Number(e.target.value))}>{[1,7,14,31].map(n => <option key={n} value={n}>{n} días</option>)}</select></label>
            <button type="button" disabled={archiveBusy} onClick={() => setArchiveVersion(v => v+1)}>Actualizar historial</button>
            {archiveError && <p role="alert">No se pudo cargar el historial.</p>}
            {archiveBusy && <p>Cargando historial…</p>}
            <p className="text-muted text-xs">El filtro de equipo se aplica a las páginas cargadas.</p>
            <label>Equipo <select value={selected} onChange={e => setSelected(e.target.value)}><option value="">Todos</option>{archiveDevices.map(row => <option key={row.installation_id || 'legacy:' + row.username} value={row.installation_id || 'legacy:' + row.username}>{row.username} · {row.installation_id || 'Sin identificador'}</option>)}</select></label>
            {selected ? <BatteryHistory rows={visibleHistory}/> : <p className="text-sm">Seleccioná un equipo para graficar su batería.</p>}
            {visibleHistory.map((row, i) => <p key={i} className="text-sm">{new Date(row.at).toLocaleString()} · {row.username} · Celular {battery(row.battery_percent)} · Auricular {battery(row.headset_battery_percent)}</p>)}
            {archive?.next_before && <button type="button" disabled={archiveBusy} onClick={moreHistory}>Cargar más reportes</button>}
        </details>
    </section>
}
