/**
 * Núcleo del modelo de demanda (PROY). Funciones PURAS: no tocan la base de datos,
 * por eso se prueban con `node --test` contra las predicciones de scikit-learn.
 *
 * El modelo exportado (src/ml/modelo_demanda.json) es el Pipeline de scikit-learn
 * (StandardScaler + OneHotEncoder + Ridge) del notebook PROY/PROY_TD_Grupo9_ML.ipynb,
 * escrito como coeficientes. La paridad con joblib se verifica en el notebook (dif. < 1e-9)
 * y en server/test/ml.test.js.
 */
const fs = require('fs');
const path = require('path');

const RUTA_MODELO = path.join(__dirname, '../ml/modelo_demanda.json');

function cargarModelo(ruta = RUTA_MODELO) {
    const m = JSON.parse(fs.readFileSync(ruta, 'utf8'));
    for (const campo of ['version', 'coeficientes', 'intercepto', 'escalado', 'variables', 'productos', 'residuos_validacion']) {
        if (m[campo] === undefined) throw new Error(`Modelo inválido: falta "${campo}"`);
    }
    return m;
}

/** Día de la semana con lunes = 0 ... domingo = 6 (como pandas dayofweek). */
const diaSemana = (ymd) => (new Date(`${ymd}T00:00:00Z`).getUTCDay() + 6) % 7;

/** Predicción cruda del Ridge: z = intercepto + Σ coef·x. Réplica exacta del pipeline. */
function predecirFila(m, x) {
    let z = m.intercepto;
    for (const v of m.variables.numericas) {
        z += ((x[v] - m.escalado.media[v]) / m.escalado.escala[v]) * m.coeficientes[`num__${v}`];
    }
    for (const v of m.variables.binarias) z += x[v] * m.coeficientes[`bin__${v}`];
    for (const v of m.variables.categoricas) z += m.coeficientes[`cat__${v}_${x[v]}`] || 0; // categoría desconocida -> 0 (handle_unknown='ignore')
    return z;
}

/**
 * Variables del modelo a partir de la serie diaria del producto.
 * @param {Map<string, number>} unidadesPorDia  'YYYY-MM-DD' -> unidades (días sin venta = 0)
 * @param {string} fecha  día a predecir
 */
function construirVariables(m, unidadesPorDia, fecha, productoId, sumarDias) {
    const u = (k) => unidadesPorDia.get(sumarDias(fecha, -k)) || 0;
    const media = (n) => { let s = 0; for (let k = 1; k <= n; k++) s += u(k); return s / n; };
    const dow = diaSemana(fecha);
    return {
        lag_1: u(1), lag_7: u(7), media_7: media(7), media_14: media(14),
        fin_de_semana: dow >= 5 ? 1 : 0,
        fecha_especial: (m.fechas_especiales || []).includes(fecha) ? 1 : 0,
        dia_semana: String(dow),
        producto_id: String(productoId),
    };
}

/** Cuantil empírico (interpolación lineal, igual que numpy.quantile por defecto). */
function cuantil(ordenado, q) {
    const pos = (ordenado.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    return ordenado[lo] + (ordenado[hi] - ordenado[lo]) * (pos - lo);
}

/** P(demanda <= q) estimada con la distribución de residuos de validación. */
function probabilidadCubrir(m, prediccion, cantidad) {
    const r = m.residuos_validacion;
    const limite = cantidad - prediccion;
    let n = 0;
    for (const e of r) if (e <= limite) n++;
    return n / r.length;
}

/**
 * Convierte la predicción en una decisión de compra (umbral configurable).
 * modo 'costo'    : ceil(pred + margen del producto) -> margen por costo de faltar vs sobrar (newsvendor)
 * modo 'redondeo' : ceil(pred) -> regla de APF3
 * margenExtra     : unidades adicionales que la propietaria decide sumar (por defecto 0)
 */
function decidirCompra(m, productoId, prediccion, { modo = 'costo', margenExtra = 0 } = {}) {
    const margen = modo === 'costo' ? (m.umbral_compra?.margen?.[String(productoId)] || 0) : 0;
    const sugeridas = Math.max(0, Math.ceil(prediccion + margen + Number(margenExtra || 0)));
    return {
        unidades_sugeridas: sugeridas,
        probabilidad_cubrir_demanda: +probabilidadCubrir(m, prediccion, sugeridas).toFixed(3),
        intervalo_80: [
            +Math.max(0, prediccion + cuantil(m.residuos_validacion, 0.10)).toFixed(2),
            +Math.max(0, prediccion + cuantil(m.residuos_validacion, 0.90)).toFixed(2),
        ],
    };
}

/**
 * ¿La predicción es plausible? Fuera de rango se acota y la decisión se escala a la propietaria:
 *  - mayor que factor × máximo histórico            -> se muestra el máximo histórico
 *  - negativa anómala (< -1) o no numérica          -> se muestra la media histórica del producto
 *  - variables de entrada mayores que factor × máx. -> el modelo estaría extrapolando
 */
function revisarRango(m, productoId, prediccion, x = null) {
    const p = m.productos[String(productoId)] || {};
    const maxHist = p.max_historico ?? Infinity;
    const factor = m.rango_valido?.factor_max_historico || 2;
    const limite = factor * maxHist;
    const media = Number.isFinite(p.media_historica) ? p.media_historica : 0;
    if (x) {
        const fuera = m.variables.numericas.filter(v => Number.isFinite(x[v]) && x[v] > limite);
        if (fuera.length) {
            return { ok: false, valor: media, limite,   // el modelo extrapolaría: se muestra la media histórica del producto
                motivo: `datos de entrada fuera del rango conocido (${fuera.map(v => `${v} = ${x[v]}`).join(', ')}; máximo histórico ${maxHist})` };
        }
    }
    if (!Number.isFinite(prediccion)) return { ok: false, valor: media, limite, motivo: 'el modelo devolvió un valor no numérico' };
    if (prediccion > limite) return { ok: false, valor: maxHist, limite, motivo: `predicción de ${prediccion.toFixed(1)} u. mayor que el límite de ${limite.toFixed(0)} u.` };
    if (prediccion < -1) return { ok: false, valor: media, limite, motivo: `predicción negativa (${prediccion.toFixed(1)} u.)` };
    return { ok: true, valor: Math.max(0, prediccion), limite };
}

module.exports = {
    RUTA_MODELO, cargarModelo, diaSemana, predecirFila, construirVariables,
    cuantil, probabilidadCubrir, decidirCompra, revisarRango,
};
