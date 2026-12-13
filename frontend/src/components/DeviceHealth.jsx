import { useEffect, useState } from 'react'
import api from '../api/axiosClient'

export default function DeviceHealth() {
    const [report, setReport] = useState(null)
    const [error, setError] = useState(false)
    const [now, setNow] = useState(Date.now())
    const [warning, setWarning] = useState(() => {
        const n = Number(localStorage.getItem('deviceHealthWarning') ?? 20)
        return Number.isFinite(n) && n >= 0 && n <= 100 ? n : 20
    })
    const [critical, setCritical] = useState(() => {
        const n = Number(localStorage.getItem('deviceHealthCritical') ?? 10)
        return Number.isFinite(n) && n >= 0 && n <= 100 ? n : 10
    })
    const [selected, setSelected] = useState('')
    useEffect(() => {
        localStorage.setItem('deviceHealthWarning', String(warning))
        localStorage.setItem('deviceHealthCritical', String(critical))
    }, [warning, critical])
    useEffect(() => {
        let active = true, pending = false
        const refresh = async () => {
            if (pending) return
            pending = true
            try {
                const { data } = await api.get('/load-control/device-diagnostics', { params: { days: 1 }, timeout: 10000 })
                if (active) { setReport(data); setError(false) }
            } catch { if (active) setError(true) }
            finally { pending = false; if (active) setNow(Date.now()) }
        }
        refresh()
        const timer = setInterval(refresh, 15000)
        return () => { active = false; clearInterval(timer) }
    }, [])
    const history = (report?.recent || []).filter(row => row.event === 'device_health')
    const latest = [...new Map([...history].reverse().map(row => [row.installation_id || 'legacy:' + row.username, row])).values()]
    const visibleHistory = selected ? history.filter(row => (row.installation_id || 'legacy:' + row.username) === selected) : history
    const battery = value => value == null ? 'N/D' : value + '%' + (value < critical ? ' · Crítica' : value < warning ? ' · Baja' : '')
    return <section className="space-y-3 rounded-xl border p-4">
        <h2 className="text-lg font-semibold">Salud de dispositivos</h2>
        <p className="text-muted text-sm">Último reporte por instalación; versiones anteriores se agrupan por operario. Solo aplicación visible.</p>
        {error && <p role="alert">No se pudo actualizar. Los datos anteriores pueden estar desactualizados.</p>}
        {report && !report.enabled && <p>Telemetría deshabilitada en el servidor.</p>}
        <div className="flex flex-wrap gap-4 text-sm">
            <label>Advertencia (%) <input type="number" min={critical} max="100" value={warning} onChange={e => setWarning(Math.max(critical, Math.min(100, Number(e.target.value))))}/></label>
            <label>Crítica (%) <input type="number" min="0" max={warning} value={critical} onChange={e => setCritical(Math.max(0, Math.min(warning, Number(e.target.value))))}/></label>
        </div>
        <p className="text-muted text-xs">Umbrales guardados en este navegador, no compartidos con otros supervisores.</p>
        {!report && !error && <p>Cargando diagnóstico…</p>}
        {report && !latest.length && <p>Sin reportes recientes de salud.</p>}
        <div className="grid gap-3 sm:grid-cols-2">
            {latest.map(row => <article key={row.installation_id || 'legacy:' + row.username} className="rounded-lg border p-3">
                <h3 className="font-semibold">{row.username || 'Operario desconocido'}</h3>
                <p className="text-muted text-xs">Equipo: {row.installation_id || 'Sin identificador'}</p>
                <p>{now - Date.parse(row.at) > 120000 ? 'Sin reporte reciente' : 'Reporte reciente'}</p>
                <p>Celular: {battery(row.battery_percent)} {row.charging === true ? '· Cargando' : ''}</p>
                <p>Temperatura: {row.battery_temperature_tenths == null ? 'N/D' : row.battery_temperature_tenths / 10 + ' °C'}</p>
                <p>Audio Bluetooth: {row.bluetooth_audio_available == null ? 'N/D' : row.bluetooth_audio_available ? 'Disponible' : 'No detectado'}</p>
                <p>Auricular: {battery(row.headset_battery_percent)}</p>
                <p className="text-muted text-xs">{new Date(row.at).toLocaleString()}</p>
            </article>)}
        </div>
        <details><summary>Historial reciente ({visibleHistory.length})</summary>
            <label>Equipo <select value={selected} onChange={e => setSelected(e.target.value)}><option value="">Todos</option>{latest.map(row => <option key={row.installation_id || 'legacy:' + row.username} value={row.installation_id || 'legacy:' + row.username}>{row.username} · {row.installation_id || 'Sin identificador'}</option>)}</select></label>
            {visibleHistory.map((row, i) => <p key={i} className="text-sm">{new Date(row.at).toLocaleString()} · {row.username} · Celular {battery(row.battery_percent)} · Auricular {battery(row.headset_battery_percent)}</p>)}
        </details>
    </section>
}
