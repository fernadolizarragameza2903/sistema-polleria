import { useState, useEffect } from 'react';
import { BrainCircuit, RefreshCw, Download, AlertTriangle, CheckCircle, Send, Settings2, History } from 'lucide-react';
import api from '../api/axios';
import toast from 'react-hot-toast';
import useAuthStore from '../store/authStore';

/**
 * PROY · Predicción de demanda integrada al flujo del MVP.
 * La pantalla traduce la salida del modelo a una decisión de negocio:
 * cuántas unidades preparar o comprar mañana y qué tan seguro es cubrir la demanda.
 */
const hoyLima = () => new Date(Date.now() - 5 * 3600 * 1000).toISOString().slice(0, 10);
const sumarDias = (ymd, n) => { const d = new Date(`${ymd}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

const FUENTE = {
    modelo: { txt: 'Modelo', chip: 'chip-success' },
    modelo_acotado: { txt: 'Fuera de rango', chip: 'chip-error' },
    respaldo_media_movil: { txt: 'Regla simple (7 días)', chip: 'chip-warning' },
    respaldo_media_historica: { txt: 'Promedio histórico', chip: 'chip-warning' },
};

function ChipFuente({ fuente }) {
    const f = FUENTE[fuente] || { txt: fuente, chip: 'chip-info' };
    return <span className={`chip ${f.chip}`}>{f.txt}</span>;
}

export default function Demanda() {
    const { usuario } = useAuthStore();
    const esAdmin = usuario?.rol === 'administrador';
    const [estado, setEstado] = useState(null);
    const [fecha, setFecha] = useState(sumarDias(hoyLima(), 1));
    const [lote, setLote] = useState(null);
    const [cargando, setCargando] = useState(false);
    const [errorLote, setErrorLote] = useState('');

    const [form, setForm] = useState({ producto_id: '', fecha: sumarDias(hoyLima(), 1), manual: false, unidades_ayer: '', unidades_hace_7_dias: '', media_7_dias: '', media_14_dias: '' });
    const [resultado, setResultado] = useState(null);
    const [errorForm, setErrorForm] = useState('');
    const [enviando, setEnviando] = useState(false);

    const [cfg, setCfg] = useState(null);
    const [registro, setRegistro] = useState([]);

    const cargarEstado = async () => {
        try {
            const r = await api.get('/ml/estado');
            setEstado(r.data);
            setCfg({
                ml_activo: r.data.configuracion.activo ? 'true' : 'false',
                ml_simular_demora_ms: String(r.data.configuracion.demoraMs),
                ml_modo_compra: r.data.configuracion.modo,
                ml_margen_extra: String(r.data.configuracion.margenExtra),
                origen_ventas_nuevas: r.data.configuracion.origenVentas,
            });
        } catch (e) { toast.error(e.response?.data?.msg || 'No se pudo leer el estado del modelo'); }
    };

    const cargarLote = async (f = fecha) => {
        setCargando(true); setErrorLote('');
        try {
            const r = await api.get('/ml/compra-sugerida', { params: { fecha: f } });
            setLote(r.data);
        } catch (e) {
            setLote(null);
            setErrorLote(e.response?.data?.msg || 'No se pudo calcular la compra sugerida');
        } finally { setCargando(false); }
    };

    const cargarRegistro = async () => {
        if (!esAdmin) return;
        try { const r = await api.get('/ml/predicciones', { params: { limite: 25 } }); setRegistro(r.data.predicciones); } catch { /* sin permiso o sin datos */ }
    };

    useEffect(() => { cargarEstado(); cargarLote(); cargarRegistro(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

    const probar = async (e) => {
        e.preventDefault();
        setErrorForm(''); setResultado(null);
        // Validación en el navegador (la API vuelve a validar)
        if (!form.producto_id) return setErrorForm('Elija un producto.');
        if (!/^\d{4}-\d{2}-\d{2}$/.test(form.fecha)) return setErrorForm('La fecha debe tener el formato AAAA-MM-DD.');
        const body = { fecha: form.fecha, producto_id: form.producto_id };
        if (form.manual) {
            for (const k of ['unidades_ayer', 'unidades_hace_7_dias', 'media_7_dias', 'media_14_dias']) body[k] = form[k];
        }
        setEnviando(true);
        try {
            const r = await api.post('/ml/prediccion', body);
            setResultado(r.data.resultado);
            cargarRegistro();
        } catch (err) {
            setErrorForm(err.response?.data?.msg || 'No se pudo obtener la predicción');
        } finally { setEnviando(false); }
    };

    const guardarCfg = async () => {
        try {
            await api.put('/configuracion', { configuracion: cfg });
            toast.success('Configuración del modelo guardada');
            cargarEstado();
        } catch (e) { toast.error(e.response?.data?.msg || 'No se pudo guardar'); }
    };

    const descargar = async (ruta, nombre) => {
        try {
            const r = await api.get(ruta, { responseType: 'blob' });
            const url = URL.createObjectURL(r.data);
            const a = document.createElement('a'); a.href = url; a.download = nombre; a.click(); URL.revokeObjectURL(url);
        } catch { toast.error('No se pudo descargar el archivo'); }
    };

    const productos = estado?.modelo?.productos || [];
    const modeloActivo = estado?.configuracion?.activo && estado?.modelo?.cargado;

    return (
        <div>
            <div className="page-header">
                <div>
                    <div className="page-title">Demanda y compra sugerida</div>
                    <div className="page-subtitle">
                        Predicción con IA · modelo {estado?.modelo?.version || '...'} · {estado?.modelo?.algoritmo || ''}
                    </div>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {esAdmin && <button className="btn btn-secondary" onClick={() => descargar('/ml/dataset.csv', 'dataset_demanda_diaria.csv')}><Download size={14} /> Dataset</button>}
                    <button className="btn btn-secondary" onClick={() => { cargarEstado(); cargarLote(); cargarRegistro(); }}><RefreshCw size={14} /> Actualizar</button>
                </div>
            </div>

            <div className="card mb-4" style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
                <BrainCircuit size={28} color="var(--primary, #e91e8c)" style={{ flexShrink: 0 }} />
                <div style={{ fontSize: 13, lineHeight: 1.6 }}>
                    <strong>¿Qué hace esta pantalla?</strong> Estima cuántas unidades se venderán de los 12 productos principales y sugiere
                    cuántas <strong>preparar o comprar</strong>. La cantidad sugerida pesa lo que cuesta quedarse corto (venta perdida) frente a lo
                    que cuesta pasarse (merma): por eso en gaseosas sugiere un poco más que en platos perecibles. Es una <strong>sugerencia</strong>:
                    la decisión final es de la propietaria. Si el modelo falla, el sistema usa la regla simple (promedio de los últimos 7 días) y lo avisa.
                    <div style={{ marginTop: 6 }}>
                        Estado: {modeloActivo
                            ? <span className="chip chip-success"><CheckCircle size={12} /> Modelo activo</span>
                            : <span className="chip chip-warning"><AlertTriangle size={12} /> Regla de respaldo</span>}
                        {estado?.modelo?.metricas_test && (
                            <span style={{ marginLeft: 10, color: 'var(--text-muted)' }}>
                                Error medio en prueba: {estado.modelo.metricas_test.MAE} u. por producto-día (regla simple: {estado.modelo.metricas_test.MAE_linea_base_ma7})
                            </span>
                        )}
                    </div>
                </div>
            </div>

            <div className="card mb-4">
                <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                    <div className="card-title">Compra sugerida para el día</div>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        <input type="date" className="form-control" value={fecha} onChange={e => setFecha(e.target.value)} style={{ width: 170 }} />
                        <button className="btn btn-primary" onClick={() => cargarLote(fecha)} disabled={cargando}>{cargando ? 'Calculando...' : 'Calcular'}</button>
                    </div>
                </div>
                {errorLote && <div className="chip chip-error" style={{ margin: 12 }}>{errorLote}</div>}
                {lote && lote.estado !== 'ok' && (
                    <div style={{ margin: '8px 0 12px', padding: 10, borderRadius: 8, background: 'rgba(245, 158, 11, .12)', fontSize: 13 }}>
                        <AlertTriangle size={14} /> {lote.resultados?.[0]?.alerta || 'Se está usando la regla de respaldo'}. Las cantidades son orientativas: confirme con la propietaria.
                    </div>
                )}
                <div className="table-container">
                    <table className="table">
                        <thead>
                            <tr>
                                <th>Producto</th><th>Venta estimada</th><th>Rango probable (80 %)</th>
                                <th>Preparar / comprar</th><th>Prob. de cubrir</th><th>Stock</th><th>Fuente</th><th>Aviso</th>
                            </tr>
                        </thead>
                        <tbody>
                            {cargando ? (
                                <tr><td colSpan={8} style={{ textAlign: 'center', padding: 30 }}><div className="loader" style={{ margin: '0 auto' }} /></td></tr>
                            ) : (lote?.resultados || []).map(r => (
                                <tr key={r.producto_id} title={r.mensaje}>
                                    <td style={{ fontWeight: 600 }}>{r.producto}</td>
                                    <td>{r.unidades_predichas} u.</td>
                                    <td style={{ color: 'var(--text-muted)' }}>{r.intervalo_80 ? `${r.intervalo_80[0]} – ${r.intervalo_80[1]} u.` : '—'}</td>
                                    <td style={{ fontWeight: 700, fontSize: 15 }}>{r.unidades_sugeridas} u.</td>
                                    <td>{r.probabilidad_cubrir_demanda !== null ? `${Math.round(r.probabilidad_cubrir_demanda * 100)} %` : '—'}</td>
                                    <td>{r.stock_actual ?? 'a pedido'}</td>
                                    <td><ChipFuente fuente={r.fuente} /></td>
                                    <td style={{ fontSize: 12, color: r.alerta ? 'var(--danger, #ef4444)' : 'var(--text-muted)' }}>{r.alerta || '—'}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
                {lote && <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 8 }}>
                    Calculado en {lote.latencia_ms} ms · días con ventas en las últimas 2 semanas: {lote.dias_con_venta_14} de 14 · cada fila quedó registrada con la versión {lote.modelo_version}. Pase el cursor sobre una fila para ver la explicación.
                </div>}
            </div>

            <div className="grid-2 mb-4">
                <div className="card">
                    <div className="card-header"><div className="card-title"><Send size={14} /> Probar una predicción</div></div>
                    <form onSubmit={probar} noValidate>
                        <div className="form-row">
                            <div className="form-group">
                                <label className="form-label">Producto</label>
                                <select className="form-control" value={form.producto_id} onChange={e => setForm({ ...form, producto_id: e.target.value })}>
                                    <option value="">— Elegir —</option>
                                    {productos.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}
                                    <option value="1">Oferta 5 (fuera del modelo)</option>
                                </select>
                            </div>
                            <div className="form-group">
                                <label className="form-label">Fecha (AAAA-MM-DD)</label>
                                <input className="form-control" value={form.fecha} onChange={e => setForm({ ...form, fecha: e.target.value })} placeholder="2026-12-02" />
                            </div>
                        </div>
                        <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13, margin: '4px 0 10px' }}>
                            <input type="checkbox" checked={form.manual} onChange={e => setForm({ ...form, manual: e.target.checked })} />
                            Ingresar las ventas recientes a mano (si no, se toman del sistema)
                        </label>
                        {form.manual && (
                            <div className="form-row" style={{ flexWrap: 'wrap' }}>
                                {[['unidades_ayer', 'Vendidas ayer'], ['unidades_hace_7_dias', 'Hace 7 días'], ['media_7_dias', 'Promedio 7 días'], ['media_14_dias', 'Promedio 14 días']].map(([k, l]) => (
                                    <div className="form-group" key={k} style={{ minWidth: 120 }}>
                                        <label className="form-label">{l}</label>
                                        <input className="form-control" value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} inputMode="decimal" />
                                    </div>
                                ))}
                            </div>
                        )}
                        <button className="btn btn-primary" type="submit" disabled={enviando}>{enviando ? 'Consultando...' : 'Predecir'}</button>
                    </form>
                    {errorForm && (
                        <div style={{ marginTop: 12, padding: 10, borderRadius: 8, background: 'rgba(239, 68, 68, .12)', color: 'var(--danger, #ef4444)', fontSize: 13 }}>
                            <AlertTriangle size={14} /> {errorForm}
                        </div>
                    )}
                    {resultado && (
                        <div style={{ marginTop: 12, padding: 12, borderRadius: 8, background: 'var(--bg-secondary, rgba(0,0,0,.04))', fontSize: 13, lineHeight: 1.6 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                                <strong>{resultado.producto}</strong><ChipFuente fuente={resultado.fuente} />
                            </div>
                            <div style={{ fontSize: 22, fontWeight: 700 }}>Preparar o comprar: {resultado.unidades_sugeridas} u.</div>
                            <div>{resultado.mensaje}</div>
                            {resultado.alerta && <div style={{ color: 'var(--danger, #ef4444)', marginTop: 4 }}><AlertTriangle size={12} /> {resultado.alerta}</div>}
                            <div style={{ color: 'var(--text-muted)', fontSize: 11, marginTop: 6 }}>
                                Registro #{resultado.prediccion_id} · versión {resultado.modelo_version} · {new Date(resultado.fecha_hora).toLocaleString('es-PE')}
                            </div>
                        </div>
                    )}
                </div>

                {esAdmin && cfg && (
                    <div className="card">
                        <div className="card-header"><div className="card-title"><Settings2 size={14} /> Configuración del modelo</div></div>
                        <div className="form-group">
                            <label className="form-label">Modelo de predicción</label>
                            <select className="form-control" value={cfg.ml_activo} onChange={e => setCfg({ ...cfg, ml_activo: e.target.value })}>
                                <option value="true">Activo</option>
                                <option value="false">Desactivado (usar regla de respaldo)</option>
                            </select>
                        </div>
                        <div className="form-row">
                            <div className="form-group">
                                <label className="form-label">Regla de compra</label>
                                <select className="form-control" value={cfg.ml_modo_compra} onChange={e => setCfg({ ...cfg, ml_modo_compra: e.target.value })}>
                                    <option value="costo">Según costo de faltar / sobrar</option>
                                    <option value="redondeo">Redondear la predicción</option>
                                </select>
                            </div>
                            <div className="form-group">
                                <label className="form-label">Unidades extra</label>
                                <input className="form-control" type="number" min="0" max="20" value={cfg.ml_margen_extra} onChange={e => setCfg({ ...cfg, ml_margen_extra: e.target.value })} />
                            </div>
                        </div>
                        <div className="form-row">
                            <div className="form-group">
                                <label className="form-label">Simular demora del modelo (ms)</label>
                                <select className="form-control" value={cfg.ml_simular_demora_ms} onChange={e => setCfg({ ...cfg, ml_simular_demora_ms: e.target.value })}>
                                    <option value="0">Sin demora</option>
                                    <option value="3000">3000 ms (supera el límite)</option>
                                </select>
                            </div>
                            <div className="form-group">
                                <label className="form-label">Rótulo de ventas nuevas</label>
                                <select className="form-control" value={cfg.origen_ventas_nuevas} onChange={e => setCfg({ ...cfg, origen_ventas_nuevas: e.target.value })}>
                                    <option value="prueba">prueba (demos del equipo)</option>
                                    <option value="real">real (operación de la pollería)</option>
                                </select>
                            </div>
                        </div>
                        <button className="btn btn-primary" onClick={guardarCfg}>Guardar</button>
                        <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 10, lineHeight: 1.5 }}>
                            Las ventas marcadas como <em>real</em> no se usan para entrenar: sirven para comprobar si el modelo acierta con datos de la pollería
                            {' '}(<button type="button" className="btn btn-sm btn-secondary" onClick={() => descargar('/ml/registros-reales.csv', 'registros_reales.csv')}>descargar registros reales</button>).
                        </div>
                    </div>
                )}
            </div>

            {esAdmin && (
                <div className="card">
                    <div className="card-header"><div className="card-title"><History size={14} /> Registro de predicciones (últimas 25)</div></div>
                    <div className="table-container">
                        <table className="table">
                            <thead><tr><th>#</th><th>Fecha y hora</th><th>Para el día</th><th>Producto</th><th>Predicción</th><th>Sugerido</th><th>Prob.</th><th>Fuente</th><th>Estado</th><th>Origen</th><th>Versión</th><th>ms</th></tr></thead>
                            <tbody>
                                {registro.length === 0 ? (
                                    <tr><td colSpan={12}><div className="empty-state"><History size={32} /><p>Aún no hay predicciones registradas</p></div></td></tr>
                                ) : registro.map(p => (
                                    <tr key={p.id}>
                                        <td>{p.id}</td>
                                        <td style={{ whiteSpace: 'nowrap', fontSize: 12 }}>{new Date(p.created_at).toLocaleString('es-PE')}</td>
                                        <td>{p.fecha_objetivo}</td>
                                        <td>{p.producto?.nombre}</td>
                                        <td>{p.unidades_predichas}</td>
                                        <td>{p.unidades_sugeridas}</td>
                                        <td>{p.probabilidad ?? '—'}</td>
                                        <td><ChipFuente fuente={p.fuente} /></td>
                                        <td style={{ fontSize: 12 }}>{p.estado}</td>
                                        <td style={{ fontSize: 12 }}>{p.origen_solicitud}</td>
                                        <td style={{ fontSize: 11, color: 'var(--text-muted)' }}>{p.modelo_version}</td>
                                        <td>{p.latencia_ms}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}
        </div>
    );
}
