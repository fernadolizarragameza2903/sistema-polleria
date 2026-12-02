const { Cliente } = require('../models');
const { Op } = require('sequelize');

const getAll = async (req, res) => {
    try {
        const { search } = req.query;
        const where = { activo: 1 };
        if (search) where[Op.or] = [{ nombre: { [Op.like]: `%${search}%` } }, { documento_numero: { [Op.like]: `%${search}%` } }, { telefono: { [Op.like]: `%${search}%` } }];
        const clientes = await Cliente.findAll({ where, order: [['nombre', 'ASC']] });
        res.json({ ok: true, clientes });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

const getOne = async (req, res) => {
    try {
        const c = await Cliente.findByPk(req.params.id);
        if (!c) return res.status(404).json({ ok: false, msg: 'Cliente no encontrado' });
        res.json({ ok: true, cliente: c });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

// Ley N.° 29733 y D. S. N.° 016-2024-JUS: sin consentimiento informado no se registran datos personales.
const consintio = (v) => v === true || v === 1 || v === '1' || v === 'true';

const create = async (req, res) => {
    try {
        if (!consintio(req.body.consentimiento_datos)) {
            return res.status(400).json({ ok: false, msg: 'Falta el consentimiento del cliente para tratar sus datos personales (Ley N.° 29733). Lea el aviso de privacidad y marque la casilla.' });
        }
        const cliente = await Cliente.create({ ...req.body, consentimiento_datos: 1, consentimiento_fecha: new Date() });
        res.status(201).json({ ok: true, cliente });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

const update = async (req, res) => {
    try {
        const c = await Cliente.findByPk(req.params.id);
        if (!c) return res.status(404).json({ ok: false, msg: 'Cliente no encontrado' });
        const datos = { ...req.body };
        if (consintio(datos.consentimiento_datos) && !c.consentimiento_datos) datos.consentimiento_fecha = new Date();
        if ('consentimiento_datos' in datos) datos.consentimiento_datos = consintio(datos.consentimiento_datos) ? 1 : 0;
        await c.update(datos);
        res.json({ ok: true, cliente: c });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

const remove = async (req, res) => {
    try {
        const c = await Cliente.findByPk(req.params.id);
        if (!c) return res.status(404).json({ ok: false, msg: 'Cliente no encontrado' });
        await c.update({ activo: 0 });
        res.json({ ok: true, msg: 'Cliente eliminado' });
    } catch (err) {
        res.status(500).json({ ok: false, msg: err.message });
    }
};

module.exports = { getAll, getOne, create, update, remove };
