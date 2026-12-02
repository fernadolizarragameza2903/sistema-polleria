const { DataTypes } = require('sequelize');
const sequelize = require('../config/db');

/**
 * Registro de cada predicción del modelo de demanda (PROY, Paso 2b "modelo servido").
 * Guarda entrada, salida, probabilidad, versión del modelo y fecha-hora para poder
 * reproducir cualquier resultado mostrado en la demo. Sin datos personales.
 */
const Prediccion = sequelize.define('Prediccion', {
    id: { type: DataTypes.INTEGER, primaryKey: true, autoIncrement: true },
    fecha_objetivo: { type: DataTypes.DATEONLY, allowNull: false },
    producto_id: { type: DataTypes.INTEGER, allowNull: false },
    entrada: { type: DataTypes.JSON, allowNull: false },
    salida: { type: DataTypes.JSON, allowNull: true },
    unidades_predichas: { type: DataTypes.DECIMAL(10, 2), allowNull: true },
    unidades_sugeridas: { type: DataTypes.INTEGER, allowNull: true },
    probabilidad: { type: DataTypes.DECIMAL(5, 3), allowNull: true },
    fuente: { type: DataTypes.ENUM('modelo', 'modelo_acotado', 'respaldo_media_movil', 'respaldo_media_historica'), allowNull: false },
    estado: { type: DataTypes.ENUM('ok', 'fuera_de_rango', 'modelo_no_disponible', 'tiempo_agotado', 'historial_insuficiente', 'error'), allowNull: false },
    alerta: { type: DataTypes.STRING(255), allowNull: true },
    modelo_version: { type: DataTypes.STRING(60), allowNull: false },
    latencia_ms: { type: DataTypes.INTEGER, allowNull: true },
    origen_solicitud: { type: DataTypes.ENUM('pantalla', 'venta', 'api'), defaultValue: 'pantalla' },
    usuario_id: { type: DataTypes.INTEGER, allowNull: true },
}, { tableName: 'predicciones', timestamps: true, updatedAt: false });

module.exports = Prediccion;
