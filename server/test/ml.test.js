/**
 * Pruebas del núcleo del modelo de demanda (sin base de datos).  Ejecutar:  npm test
 * fixtures_paridad.json lo genera el notebook PROY con las predicciones de scikit-learn.
 */
const test = require('node:test');
const assert = require('node:assert');
const N = require('../src/services/mlNucleo');
const fixtures = require('./fixtures_paridad.json');

const m = N.cargarModelo();
const sumarDias = (ymd, n) => { const d = new Date(`${ymd}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

test('el modelo exportado tiene versión, 12 productos y residuos de validación', () => {
    assert.match(m.version, /^PROY-\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$/);
    assert.strictEqual(Object.keys(m.productos).length, 12);
    assert.ok(m.residuos_validacion.length >= 200);
});

test('paridad con scikit-learn en 30 filas de prueba (diferencia < 1e-9)', () => {
    for (const f of fixtures) {
        const x = { ...f, dia_semana: String(f.dia_semana), producto_id: String(f.producto_id) };
        assert.ok(Math.abs(N.predecirFila(m, x) - f.esperado) < 1e-9, `fila ${JSON.stringify(f)}`);
    }
});

test('las variables usan solo días anteriores al que se predice (sin fuga)', () => {
    const serie = new Map([['2026-10-10', 5], ['2026-10-04', 2], ['2026-10-11', 99]]); // el 11 es el día a predecir
    const x = N.construirVariables(m, serie, '2026-10-11', 3, sumarDias);
    assert.strictEqual(x.lag_1, 5);
    assert.strictEqual(x.lag_7, 2);
    assert.strictEqual(x.media_7, 7 / 7);
    assert.strictEqual(x.dia_semana, '6');   // 11/10/2026 es domingo
    assert.strictEqual(x.fin_de_semana, 1);
});

test('fechas especiales se marcan (Día del Pollo a la Brasa 2026)', () => {
    const x = N.construirVariables(m, new Map(), '2026-07-19', 3, sumarDias);
    assert.strictEqual(x.fecha_especial, 1);
});

test('umbral por costo: bebidas embotelladas llevan margen mayor que platos perecibles', () => {
    const plato = N.decidirCompra(m, 3, 2.0);       // Oferta Paukeñito (perecible)
    const gaseosa = N.decidirCompra(m, 93, 2.0);    // Inca Kola 500 ml (no perecible)
    assert.ok(gaseosa.unidades_sugeridas > plato.unidades_sugeridas);
    assert.ok(gaseosa.probabilidad_cubrir_demanda > plato.probabilidad_cubrir_demanda);
    const apf3 = N.decidirCompra(m, 93, 2.0, { modo: 'redondeo' });
    assert.strictEqual(apf3.unidades_sugeridas, 2);
});

test('predicción fuera de rango se acota al máximo histórico', () => {
    const r = N.revisarRango(m, 3, 500);
    assert.strictEqual(r.ok, false);
    assert.strictEqual(r.valor, m.productos['3'].max_historico);
    assert.strictEqual(N.revisarRango(m, 3, NaN).ok, false);
    assert.strictEqual(N.revisarRango(m, 3, -0.4).valor, 0);
    assert.strictEqual(N.revisarRango(m, 3, 2.5).ok, true);
    assert.strictEqual(N.revisarRango(m, 3, -5).ok, false);
    const x = { lag_1: 300, lag_7: 1, media_7: 1, media_14: 1 };
    assert.strictEqual(N.revisarRango(m, 3, 2, x).ok, false);   // entrada fuera del rango conocido
});

test('probabilidad de cubrir la demanda es creciente con la cantidad', () => {
    assert.ok(N.probabilidadCubrir(m, 2, 1) < N.probabilidadCubrir(m, 2, 3));
    assert.ok(N.probabilidadCubrir(m, 2, 100) === 1);
});
