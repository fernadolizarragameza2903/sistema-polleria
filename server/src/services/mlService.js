/**
 * Servicio de inferencia del modelo de demanda (PROY · Paso 2b y Paso 3).
 *
 * Flujo: dato capturado por el POS (detalle_ventas) -> variables (rezagos y medias móviles)
 * -> modelo exportado -> predicción + cantidad sugerida (umbral por costo) -> registro en la
 * tabla `predicciones` -> la interfaz muestra la recomendación en lenguaje de negocio.
 *
 * Degradación controlada (Tabla 13 del informe):
 *  - modelo desactivado o no cargado  -> regla simple (media móvil de 7 días)
 *  - el modelo tarda más del límite   -> regla simple
 *  - historial insuficiente (< 7 días con ventas en los últimos 14) -> media histórica del producto
 *  - predicción fuera de rango        -> se acota al máximo histórico y se escala a la propietaria
 */
const { sequelize, Producto, Configuracion, Prediccion } = require('../models');
const { TZ_NEGOCIO, fechaLocal, sumarDias, rangoUTC } = require('../helpers/fechasNegocio');
const N = require('./mlNucleo');

let MODELO = null;
let ERROR_CARGA = null;
try { MODELO = N.cargarModelo(); } catch (e) { ERROR_CARGA = e.message; console.error('⚠️  Modelo de demanda no cargado:', e.message); }

const CONFIG_POR_DEFECTO = {
    ml_activo: 'true',              // 'false' simula el servicio de inferencia caído (demo de degradación)
    ml_timeout_ms: '1500',          // límite de espera de la inferencia
    ml_simular_demora_ms: '0',      // demora artificial para demostrar el límite de tiempo
    ml_modo_compra: 'costo',        // 'costo' (umbral newsvendor del PROY) | 'redondeo' (regla de APF3)
    ml_margen_extra: '0',           // unidades extra que decide la propietaria
    origen_ventas_nuevas: 'prueba', // 'real' cuando la MiPYME opera el sistema; 'prueba' para demos del equipo
};
const MIN_DIAS_CON_VENTA = 7;

async function leerConfigML() {
    const filas = await Configuracion.findAll({ where: { clave: Object.keys(CONFIG_POR_DEFECTO) }, raw: true });
    const cfg = { ...CONFIG_POR_DEFECTO };
    for (const f of filas) if (f.valor !== null && f.valor !== '') cfg[f.clave] = String(f.valor);
    return {
        activo: cfg.ml_activo === 'true' || cfg.ml_activo === '1',
        timeoutMs: Math.min(Math.max(parseInt(cfg.ml_timeout_ms, 10) || 1500, 100), 10000),
        demoraMs: Math.min(Math.max(parseInt(cfg.ml_simular_demora_ms, 10) || 0, 0), 15000),
        modo: cfg.ml_modo_compra === 'redondeo' ? 'redondeo' : 'costo',
        margenExtra: Math.min(Math.max(parseFloat(cfg.ml_margen_extra) || 0, 0), 20),
        origenVentas: ['real', 'prueba', 'simulado'].includes(cfg.origen_ventas_nuevas) ? cfg.origen_ventas_nuevas : 'prueba',
    };
}

const productosModelo = () => (MODELO ? Object.keys(MODELO.productos).map(Number) : []);
const estadoModelo = () => ({
    cargado: !!MODELO, error: ERROR_CARGA,
    version: MODELO?.version || 'sin-modelo',
    algoritmo: MODELO?.algoritmo, entrenado_con: MODELO?.entrenado_con, metricas_test: MODELO?.metricas_test,
    productos: MODELO ? Object.entries(MODELO.productos).map(([id, p]) => ({ id: Number(id), nombre: p.nombre, categoria: p.categoria })) : [],
});

/** Unidades vendidas por producto y día (hora de Lima) en los 28 días previos a `fecha`. */
async function cargarHistorial(fecha) {
    const desde = sumarDias(fecha, -28), hasta = sumarDias(fecha, -1);
    const { inicio, fin } = rangoUTC(desde, hasta);
    const filas = await sequelize.query(
        `SELECT DATE(CONVERT_TZ(v.created_at, '+00:00', :tz)) AS dia, d.producto_id, SUM(d.cantidad) AS u
           FROM detalle_ventas d JOIN ventas v ON v.id = d.venta_id
          WHERE v.estado = 'completada' AND v.created_at BETWEEN :inicio AND :fin
          GROUP BY dia, d.producto_id`,
        { replacements: { tz: TZ_NEGOCIO, inicio, fin }, type: sequelize.QueryTypes.SELECT });
    const porProducto = new Map();
    const diasConVenta = new Set();
    for (const f of filas) {
        const dia = f.dia instanceof Date ? f.dia.toISOString().slice(0, 10) : String(f.dia).slice(0, 10);
        if (dia >= sumarDias(fecha, -14)) diasConVenta.add(dia);
        if (!porProducto.has(f.producto_id)) porProducto.set(f.producto_id, new Map());
        porProducto.get(f.producto_id).set(dia, parseFloat(f.u));
    }
    return { porProducto, diasConVenta: diasConVenta.size };
}

const esperar = (ms) => new Promise(r => setTimeout(r, ms));
const conLimite = (promesa, ms) => Promise.race([
    promesa, new Promise((_, rej) => setTimeout(() => rej(Object.assign(new Error('tiempo agotado'), { codigo: 'TIMEOUT' })), ms)),
]);
const fmtFecha = (ymd) => new Date(`${ymd}T12:00:00Z`).toLocaleDateString('es-PE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });

/**
 * Predice la demanda de varios productos para `fecha` y registra cada predicción.
 * @param {object} p
 * @param {string} p.fecha 'YYYY-MM-DD'
 * @param {number[]} p.productoIds
 * @param {object} [p.manuales] variables enviadas por el usuario (solo para un producto)
 */
async function predecirLote({ fecha, productoIds, manuales = null, usuarioId = null, origen = 'pantalla' }) {
    const t0 = Date.now();
    const cfg = await leerConfigML();
    const hist = await cargarHistorial(fecha);
    const productos = await Producto.findAll({ where: { id: productoIds }, attributes: ['id', 'nombre', 'stock', 'stock_minimo', 'unidad'], raw: true });
    const infoProd = new Map(productos.map(p => [p.id, p]));

    // Variables de cada producto (desde la BD o enviadas por el usuario)
    const casos = productoIds.map(pid => {
        const serie = hist.porProducto.get(pid) || new Map();
        const x = MODELO ? N.construirVariables(MODELO, serie, fecha, pid, sumarDias) : null;
        if (x && manuales) {
            x.lag_1 = manuales.unidades_ayer; x.lag_7 = manuales.unidades_hace_7_dias;
            x.media_7 = manuales.media_7_dias; x.media_14 = manuales.media_14_dias;
        }
        let ma7 = 0; for (let k = 1; k <= 7; k++) ma7 += serie.get(sumarDias(fecha, -k)) || 0;
        return { pid, x, ma7: ma7 / 7 };
    });

    // Inferencia (el "servicio" que puede fallar o tardar), con límite de tiempo
    let estadoGlobal = 'ok', crudas = null;
    if (!MODELO || !cfg.activo) estadoGlobal = 'modelo_no_disponible';
    else if (!manuales && hist.diasConVenta < MIN_DIAS_CON_VENTA) estadoGlobal = 'historial_insuficiente';
    else {
        try {
            crudas = await conLimite((async () => {
                if (cfg.demoraMs) await esperar(cfg.demoraMs);
                return casos.map(c => N.predecirFila(MODELO, c.x));
            })(), cfg.timeoutMs);
        } catch (e) {
            estadoGlobal = e.codigo === 'TIMEOUT' ? 'tiempo_agotado' : 'error';
        }
    }
    const latencia = Date.now() - t0;
    const version = MODELO?.version || 'sin-modelo';

    const resultados = [];
    for (let i = 0; i < casos.length; i++) {
        const { pid, x, ma7 } = casos[i];
        const prod = infoProd.get(pid) || { nombre: MODELO?.productos?.[pid]?.nombre || `Producto ${pid}` };
        // stock >= 900 es el centinela de productos preparados a pedido (el catálogo usa 999)
        const stockControlado = prod.stock !== undefined && prod.stock !== null && prod.stock < 900;
        let r;
        if (estadoGlobal === 'ok') {
            const rango = N.revisarRango(MODELO, pid, crudas[i], x);
            const pred = rango.valor;
            const dec = N.decidirCompra(MODELO, pid, pred, { modo: cfg.modo, margenExtra: cfg.margenExtra });
            const p = Math.round(dec.probabilidad_cubrir_demanda * 100);
            r = {
                fuente: rango.ok ? 'modelo' : 'modelo_acotado', estado: rango.ok ? 'ok' : 'fuera_de_rango',
                unidades_predichas: +pred.toFixed(2), ...dec,
                alerta: rango.ok ? null : `Fuera de rango: ${rango.motivo}. Confirmar con la propietaria antes de comprar`,
                mensaje: rango.ok
                    ? `Para el ${fmtFecha(fecha)} se estima vender ${pred.toFixed(1)} u. de ${prod.nombre}. Prepare o compre ${dec.unidades_sugeridas} u.: con esa cantidad se cubre la demanda en ~${p} % de los días parecidos.`
                    : `Resultado fuera de rango para ${prod.nombre} (${rango.motivo}). Se muestra un valor acotado (${pred.toFixed(1)} u.) y la decisión pasa a la propietaria.`,
            };
        } else {
            const usarMa7 = estadoGlobal !== 'historial_insuficiente' && hist.diasConVenta >= MIN_DIAS_CON_VENTA;
            const valor = usarMa7 ? ma7 : (MODELO?.productos?.[pid]?.media_historica ?? ma7);
            const motivo = {
                modelo_no_disponible: 'el modelo no está disponible', tiempo_agotado: `el modelo no respondió en ${cfg.timeoutMs} ms`,
                historial_insuficiente: `solo hay ventas registradas en ${hist.diasConVenta} de los últimos 14 días`, error: 'error interno del modelo',
            }[estadoGlobal];
            r = {
                fuente: usarMa7 ? 'respaldo_media_movil' : 'respaldo_media_historica', estado: estadoGlobal,
                unidades_predichas: +valor.toFixed(2), unidades_sugeridas: Math.ceil(valor), probabilidad_cubrir_demanda: null, intervalo_80: null,
                alerta: `Regla de respaldo: ${motivo}`,
                mensaje: `No se usó el modelo porque ${motivo}. Se aplica la regla simple (${usarMa7 ? 'promedio de los últimos 7 días' : 'promedio histórico del producto'}): ${Math.ceil(valor)} u. de ${prod.nombre}. Confirme la compra con la propietaria.`,
            };
        }
        if (stockControlado && r.unidades_sugeridas > prod.stock) {
            r.alerta = [r.alerta, `Stock actual ${prod.stock}: reponer al menos ${r.unidades_sugeridas - prod.stock} ${prod.unidad || 'u.'}`].filter(Boolean).join(' · ');
        }
        const salida = {
            fecha, producto_id: pid, producto: prod.nombre, ...r,
            stock_actual: stockControlado ? prod.stock : null, modelo_version: version, fecha_hora: new Date().toISOString(),
        };
        let registro = null;
        try {
            registro = await Prediccion.create({
                fecha_objetivo: fecha, producto_id: pid,
                entrada: { fecha, producto_id: pid, variables: x, manual: !!manuales, dias_con_venta_14: hist.diasConVenta, modo_compra: cfg.modo, margen_extra: cfg.margenExtra },
                salida, unidades_predichas: r.unidades_predichas, unidades_sugeridas: r.unidades_sugeridas,
                probabilidad: r.probabilidad_cubrir_demanda, fuente: r.fuente, estado: r.estado, alerta: r.alerta?.slice(0, 255) || null,
                modelo_version: version, latencia_ms: latencia, origen_solicitud: origen, usuario_id: usuarioId,
            });
        } catch (e) { console.error('No se pudo registrar la predicción:', e.message); }
        resultados.push({ prediccion_id: registro?.id ?? null, ...salida });
    }
    return { fecha, estado: estadoGlobal, modelo_version: version, latencia_ms: latencia, dias_con_venta_14: hist.diasConVenta, resultados };
}

/** Validación de la solicitud de predicción. Devuelve { error, status } o { datos }. */
function validarSolicitud(body = {}) {
    const errores = [];
    const { fecha, producto_id } = body;
    if (fecha === undefined || fecha === null || fecha === '') errores.push('Falta la fecha');
    else if (!/^\d{4}-\d{2}-\d{2}$/.test(String(fecha)) || Number.isNaN(Date.parse(`${fecha}T00:00:00Z`))) errores.push('La fecha debe tener el formato AAAA-MM-DD');
    if (producto_id === undefined || producto_id === null || producto_id === '') errores.push('Falta el producto');
    else if (!Number.isInteger(Number(producto_id))) errores.push('El producto debe ser un número entero');
    if (errores.length) return { status: 400, error: errores.join('. ') };

    const hoy = fechaLocal();
    if (fecha < sumarDias(hoy, -400) || fecha > sumarDias(hoy, 14)) {
        return { status: 400, error: 'La fecha debe estar entre hace 400 días y los próximos 14 días' };
    }
    const pid = Number(producto_id);
    if (!productosModelo().includes(pid)) {
        return { status: 422, error: `El producto ${pid} no está entre los 12 productos que cubre el modelo. Use la media de los últimos 7 días como referencia.` };
    }
    const campos = ['unidades_ayer', 'unidades_hace_7_dias', 'media_7_dias', 'media_14_dias'];
    const enviados = campos.filter(c => body[c] !== undefined && body[c] !== null && body[c] !== '');
    let manuales = null;
    if (enviados.length) {
        if (enviados.length < campos.length) return { status: 400, error: `Faltan variables: ${campos.filter(c => !enviados.includes(c)).join(', ')}` };
        manuales = {};
        for (const c of campos) {
            const v = Number(body[c]);
            if (!Number.isFinite(v) || v < 0) return { status: 400, error: `${c} debe ser un número mayor o igual a 0` };
            if (v > 1000) return { status: 400, error: `${c} = ${v} es inverosímil para un producto-día (máximo 1000)` };
            manuales[c] = v;
        }
    }
    return { datos: { fecha, producto_id: pid, manuales } };
}

/** Predicción para el día siguiente de los productos de una venta recién registrada (no bloquea la venta). */
async function demandaTrasVenta(detalles, usuarioId) {
    const ids = [...new Set((detalles || []).map(d => Number(d.producto_id)))].filter(id => productosModelo().includes(id));
    if (!ids.length) return null;
    const manana = sumarDias(fechaLocal(), 1);
    return predecirLote({ fecha: manana, productoIds: ids, usuarioId, origen: 'venta' });
}

/** Filas producto-día con origen = real, con sus variables, para el contraste de la condición 5. */
async function registrosReales() {
    const dias = await sequelize.query(
        `SELECT DISTINCT DATE(CONVERT_TZ(created_at, '+00:00', :tz)) AS dia FROM ventas
          WHERE origen = 'real' AND estado = 'completada' ORDER BY dia`,
        { replacements: { tz: TZ_NEGOCIO }, type: sequelize.QueryTypes.SELECT });
    const filas = [];
    for (const { dia: d } of dias) {
        const dia = d instanceof Date ? d.toISOString().slice(0, 10) : String(d).slice(0, 10);
        const { inicio, fin } = rangoUTC(dia, dia);
        const reales = await sequelize.query(
            `SELECT d.producto_id, SUM(d.cantidad) AS u FROM detalle_ventas d JOIN ventas v ON v.id = d.venta_id
              WHERE v.origen = 'real' AND v.estado = 'completada' AND v.created_at BETWEEN :inicio AND :fin GROUP BY d.producto_id`,
            { replacements: { inicio, fin }, type: sequelize.QueryTypes.SELECT });
        const uReal = new Map(reales.map(r => [Number(r.producto_id), parseFloat(r.u)]));
        const hist = await cargarHistorial(dia);
        for (const pid of productosModelo()) {
            const x = N.construirVariables(MODELO, hist.porProducto.get(pid) || new Map(), dia, pid, sumarDias);
            filas.push({ fecha: dia, producto_id: pid, unidades_vendidas: uReal.get(pid) || 0, unidades_ayer: x.lag_1,
                unidades_hace_7_dias: x.lag_7, media_7_dias: +x.media_7.toFixed(4), media_14_dias: +x.media_14.toFixed(4), origen: 'real' });
        }
    }
    return filas;
}

module.exports = { leerConfigML, estadoModelo, productosModelo, predecirLote, validarSolicitud, demandaTrasVenta, registrosReales, CONFIG_POR_DEFECTO };
