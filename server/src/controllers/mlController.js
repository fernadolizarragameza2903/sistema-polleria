const { Prediccion, Producto, Usuario, sequelize } = require('../models');
const audit = require('../helpers/audit');
const ml = require('../services/mlService');
const { fechaLocal, sumarDias, esFechaValida } = require('../helpers/fechasNegocio');

/** GET /api/ml/estado — versión, productos cubiertos y configuración vigente del modelo. */
const getEstado = async (req, res) => {
    try {
        res.json({ ok: true, modelo: ml.estadoModelo(), configuracion: await ml.leerConfigML() });
    } catch (err) {
        res.status(500).json({ ok: false, msg: 'No se pudo leer el estado del modelo' });
    }
};

/** POST /api/ml/prediccion — predicción para un producto y una fecha (con validación de entrada). */
const postPrediccion = async (req, res) => {
    const v = ml.validarSolicitud(req.body);
    if (v.error) {
        await audit({ usuario_id: req.user.id, accion: 'ML_PREDICCION', modulo: 'ml', descripcion: `Solicitud rechazada (${v.status}): ${v.error}`, ip: req.ip, resultado: 'error', datos: { entrada: req.body } });
        return res.status(v.status).json({ ok: false, msg: v.error });
    }
    try {
        const r = await ml.predecirLote({ fecha: v.datos.fecha, productoIds: [v.datos.producto_id], manuales: v.datos.manuales, usuarioId: req.user.id, origen: 'pantalla' });
        res.json({ ok: true, ...r, resultado: r.resultados[0] });
    } catch (err) {
        console.error(err);
        res.status(500).json({ ok: false, msg: 'Error al calcular la predicción. Use la media de los últimos 7 días y avise al administrador.' });
    }
};

/** GET /api/ml/compra-sugerida?fecha=YYYY-MM-DD — los 12 productos del modelo (por defecto, mañana). */
const getCompraSugerida = async (req, res) => {
    const fecha = req.query.fecha || sumarDias(fechaLocal(), 1);
    const v = ml.validarSolicitud({ fecha, producto_id: ml.productosModelo()[0] });
    if (v.error) return res.status(v.status).json({ ok: false, msg: v.error });
    try {
        const r = await ml.predecirLote({ fecha, productoIds: ml.productosModelo(), usuarioId: req.user.id, origen: 'pantalla' });
        res.json({ ok: true, ...r });
    } catch (err) {
        console.error(err);
        res.status(500).json({ ok: false, msg: 'No se pudo calcular la compra sugerida' });
    }
};

/** GET /api/ml/predicciones?limite=50 — registro consultable de predicciones. */
const getPredicciones = async (req, res) => {
    try {
        const limite = Math.min(parseInt(req.query.limite, 10) || 50, 500);
        const where = {};
        if (req.query.estado) where.estado = req.query.estado;
        const filas = await Prediccion.findAll({
            where, order: [['id', 'DESC']], limit: limite,
            include: [{ model: Producto, as: 'producto', attributes: ['nombre'] }, { model: Usuario, as: 'usuario', attributes: ['nombre'] }],
        });
        const resumen = await Prediccion.findAll({
            attributes: ['estado', [sequelize.fn('COUNT', sequelize.col('id')), 'n'], [sequelize.fn('AVG', sequelize.col('latencia_ms')), 'latencia_media']],
            group: ['estado'], raw: true,
        });
        res.json({ ok: true, predicciones: filas, resumen });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

const aCSV = (filas) => {
    if (!filas.length) return '';
    const cols = Object.keys(filas[0]);
    const esc = (v) => (v === null || v === undefined ? '' : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
    return [cols.join(','), ...filas.map(f => cols.map(c => esc(f[c] instanceof Date ? f[c].toISOString().slice(0, 10) : f[c])).join(','))].join('\n');
};

/** GET /api/ml/dataset.csv — vista vw_dataset_demanda_diaria (sin datos personales). ?origen=real|simulado */
const getDataset = async (req, res) => {
    try {
        const where = ['real', 'simulado'].includes(req.query.origen) ? 'WHERE origen = :origen' : "WHERE origen <> 'prueba'";
        const filas = await sequelize.query(`SELECT * FROM vw_dataset_demanda_diaria ${where} ORDER BY fecha, producto_id, tipo_venta`,
            { replacements: { origen: req.query.origen }, type: sequelize.QueryTypes.SELECT });
        await audit({ usuario_id: req.user.id, accion: 'ML_EXPORTAR_DATASET', modulo: 'ml', descripcion: `Exportación del dataset (${filas.length} filas, origen=${req.query.origen || 'real+simulado'})`, ip: req.ip });
        res.setHeader('Content-Type', 'text/csv; charset=utf-8');
        res.setHeader('Content-Disposition', 'attachment; filename="dataset_demanda_diaria.csv"');
        res.send('﻿' + aCSV(filas));
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

/** GET /api/ml/registros-reales.csv — filas origen = real con sus variables (para PROY/data/registros_reales.csv). */
const getRegistrosReales = async (req, res) => {
    try {
        const filas = await ml.registrosReales();
        res.setHeader('Content-Type', 'text/csv; charset=utf-8');
        res.setHeader('Content-Disposition', 'attachment; filename="registros_reales.csv"');
        res.send(aCSV(filas) || 'fecha,producto_id,unidades_vendidas,unidades_ayer,unidades_hace_7_dias,media_7_dias,media_14_dias,origen');
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

module.exports = { getEstado, postPrediccion, getCompraSugerida, getPredicciones, getDataset, getRegistrosReales };
