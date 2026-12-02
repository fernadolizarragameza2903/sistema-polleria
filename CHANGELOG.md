# CHANGELOG — Sistema Paukeñito (APF2 → APF3 → PROY)

Formato: versión · avance · cambios · origen del cambio (historia de usuario, observación o riesgo).

## 2.0 — PROY (diciembre 2026)

### Modelo de Machine Learning (Paso 2)
- **Corrección de APF3 (2a)** — `PROY/PROY_TD_Grupo9_ML.ipynb`
  - La validación cruzada "temporal" de APF3 cortaba por bloques de producto (filas ordenadas por producto). Ahora se ordena por fecha y se comprueba que cada pliegue valida solo días posteriores. Con la CV corregida, Ridge elige α = 1 (antes α = 100).
  - Los 12 productos se eligen solo con datos de entrenamiento (antes con todo el periodo, incluido el test). La lista no cambia.
  - Ficha de coherencia de 7 criterios con reglas verificables y `assert` (7/7 cumplidos).
  - Todos los candidatos se reentrenan igual (train + validación) y el test se usa una sola vez (bandera `TEST_USADO`).
  - Línea base explícita: media móvil de 7 días (regla del MVP) y Dummy.
- **Ciclo de mejora (2b)**
  - (a) variables de negocio, (c) Poisson e HistGradientBoosting: no superan el umbral de mejora del 1 % en validación → se conserva el modelo corregido (decisión de parsimonia declarada antes de ver el test).
  - (d) **Umbral de compra según el costo de los errores** (newsvendor): cantidad sugerida = `ceil(predicción + margen del producto)`. En el test reduce el costo de faltantes y sobrantes de S/ 66.65 a S/ 62.47 por día frente al redondeo de APF3.
- Resultado en test: MAE 1.110 (APF3 entregado 1.142; línea base 1.206).
- **Reentrenamiento final hasta el viernes 04/12/2026**: la misma especificación se reentrena con todos los datos hasta el corte; el historial del 12/10 al 04/12 lo genera `PROY/02_generar_historial.py` (remuestreo de tickets del semestre, semilla 42) y es idéntico a lo que trae `polleria_db.sql`. Las métricas reportadas siguen siendo las de la partición fija.
- **Modelo servido**: exportado a `server/src/ml/modelo_demanda.json` (versión `PROY-2026-12-04-f80942ff`) y a joblib; paridad JSON ↔ scikit-learn verificada (< 1e-9) en el notebook y en `server/test/ml.test.js`.

### Integración en el MVP (Paso 3)
- Nueva API `/api/ml`: `POST /prediccion`, `GET /compra-sugerida`, `GET /predicciones`, `GET /estado`, `GET /dataset.csv`, `GET /registros-reales.csv` (US10 y US12).
- Cada venta registrada en el POS dispara la predicción de mañana para los productos vendidos y el POS la muestra al cajero.
- Nueva pantalla **Demanda (IA)**: compra sugerida de los 12 productos con explicación en lenguaje de negocio, rango probable al 80 %, probabilidad de cubrir la demanda, stock y aviso de reposición; formulario de prueba; configuración del modelo; registro de predicciones.
- Tabla `predicciones`: entrada, salida, probabilidad, versión del modelo, latencia y fecha-hora de cada predicción.
- **Degradación controlada**: modelo desactivado, tiempo agotado (límite configurable), historial insuficiente y predicción o entrada fuera de rango → regla de respaldo y aviso para escalar a la propietaria. Entradas inválidas → 400/422 con mensaje claro.
- Pruebas automáticas: `npm test` en `server/` (7 pruebas del núcleo del modelo).

### Datos (condición 5)
- Columna `ventas.origen` (`real` | `simulado` | `prueba`). El rótulo de las ventas nuevas se elige en Demanda (IA) > Configuración.
- Vista `vw_dataset_demanda_diaria` (Contrato de Datos de APF2) y exportación del dataset desde la interfaz.
- Historial simulado del 12/10 al 04/12/2026 escrito en `polleria_db.sql` (caja, egresos, ventas, detalle y pedidos), con numeración continua y sin textos visibles que lo distingan.
- El POS numera los tickets continuando la serie T- (antes usaba el total de ventas).

### Seguridad y normativa (Ley N.° 29733)
- Contraseñas rotadas; el login ya no muestra ni precarga credenciales; usuario `evaluador` para la demo.
- Aviso de privacidad y consentimiento obligatorio al registrar clientes (`clientes.consentimiento_datos`, `consentimiento_fecha`).
- Solo el administrador puede cambiar la configuración (`PUT /api/configuracion`).
- Los errores 500 ya no devuelven el detalle interno al navegador.
- `polleria_db.sql` y los respaldos quedan fuera de Git.

### Base de datos
- `polleria_db.sql` reconstruido (mismos datos de ventas que APF3; el dataset del contrato da las mismas 6,207 filas).
- `polleria_borrar_tablas.sql` (borra todo) y `polleria_vaciar_datos.sql` (deja la estructura sin datos de operación).

## 1.2 — APF3
- Vista del dataset sin datos personales, script de construcción, modelo exportado y prototipo de servicio de predicción en local (US10 y US12).

## 1.1 — APF2, corrección
- Credenciales de demostración alineadas con la documentación (de 12 fallos iniciales a 19 de 19 pruebas aprobadas).

## 1.0 — APF2, Sprint 1
- MVP desplegado: sesión por rol, venta con control de stock, anulación, caja, dashboard, resumen por WhatsApp, maestros y auditoría (US01–US09).
