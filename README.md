# Sistema de Polleria

Sistema web para la gestion operativa de una polleria (Paukeñito Pollos & Parrillas, San Martin de Porres). Incluye punto de venta, ventas, pedidos, caja, inventario, compras, clientes, proveedores, promociones, CRM, reportes, usuarios, roles, logs de auditoria y, desde el Proyecto Final (PROY), **prediccion de demanda con Machine Learning integrada al flujo de venta**.

## Contexto del proyecto (curso Innovacion y Transformacion Digital, UTP, Grupo 9)

| Avance | Que se entrego | Donde esta |
|---|---|---|
| APF1 | Diagnostico: la propietaria consolida ventas a mano (3-5 h/semana) y decide por experiencia (85 %). | Informe (fuera del repo) |
| APF2 | MVP web (Lean Startup + Scrum) desplegado en Render + MySQL en Aiven. | `client/`, `server/` |
| APF3 | Modelo de regresion de demanda por producto-dia (Ridge), notebook y prototipo de servicio local. | `APF3/` |
| PROY | Correccion del modelo de APF3, ciclo de mejora, modelo servido por el backend, pantalla Demanda (IA), degradacion controlada, registro de predicciones, Ley 29733. | `PROY/`, `server/src/ml`, `server/src/services/ml*.js`, `client/src/pages/Demanda.jsx` |

Cambios detallados: [`CHANGELOG.md`](CHANGELOG.md).

### Resultados del modelo (PROY, reproducibles con `random_state = 42`)

| Modelo (test 21/09-11/10, 252 producto-dias) | MAE |
|---|---|
| Linea base: media movil 7 dias (regla del MVP) | 1.206 |
| APF3 entregado (Ridge alpha=100, metricas reportadas) | 1.142 |
| **APF3 corregido (Ridge alpha=1, CV cronologica) = modelo final** | **1.110** |
| Mejores variantes de la mejora (a)/(c) | 1.098-1.134 (no elegidas: no superaron el umbral de 1 % en validacion) |

Mejora adoptada (d): cantidad sugerida segun el costo de faltar vs sobrar. Costo de errores de compra en test: regla del MVP S/ 64.32/dia, redondeo de APF3 S/ 66.65/dia, **PROY S/ 62.47/dia**. Todo con datos **simulados**; las cifras en soles son estimaciones a precio y costo de catalogo.

Version del modelo servido: `PROY-2026-12-04-f80942ff` (ver `GET /api/health`).

**Fecha de corte de los datos: viernes 04/12/2026** (la prueba del sistema es el sabado 05/12). La comparacion APF3 -> PROY usa la particion fija de APF3 (test 21/09-11/10). Despues, la misma especificacion (Ridge alpha=1) se reentrena con todos los datos hasta el corte (`PROY/data/dataset_demanda_diaria_final.csv`, 7,990 filas). El historial del 12/10 al corte es simulado: `PROY/02_generar_historial.py` arma cada dia remuestreando tickets reales del semestre base del mismo dia de la semana (semilla 42, reproducible) y lo escribe en `polleria_db.sql`; el dataset final es exactamente lo que muestra la base despues de importar (verificado fila por fila). Para cambiar el corte: `python 02_generar_historial.py ../polleria_db.sql AAAA-MM-DD`, luego el builder y el notebook (la version cambia sola).

## Tecnologias

- Frontend: React 18, Vite, React Router, Axios, Zustand, Chart.js, Lucide React.
- Backend: Node.js, Express, Sequelize, MySQL, JWT, Multer, PDFKit, ExcelJS, Nodemailer.
- Base de datos: MySQL 8 (Aiven en produccion).
- ML: Python 3, scikit-learn, pandas (entrenamiento en `PROY/`). La inferencia corre en el backend Node a partir del modelo exportado a JSON (mismo calculo que el Pipeline de scikit-learn, paridad < 1e-9), asi el modelo se ejecuta en el servidor de Render sin un servicio Python aparte.

## Estructura del proyecto

```text
sistema-polleria/
|-- client/                     # React + Vite
|   `-- src/pages/Demanda.jsx   # PROY: compra sugerida, prueba de prediccion, configuracion y registro
|-- server/                     # API REST con Express
|   |-- src/ml/modelo_demanda.json   # modelo exportado por el notebook PROY (no editar a mano)
|   |-- src/services/mlNucleo.js     # calculo puro del modelo (probado con node --test)
|   |-- src/services/mlService.js    # variables desde la BD, degradacion, registro en `predicciones`
|   |-- src/controllers/mlController.js, src/routes/mlRoutes.js   # /api/ml
|   `-- test/                        # npm test (paridad y reglas del modelo)
|-- APF3/                       # notebook y artefactos de APF3 (referencia, no se modifica)
|-- PROY/                       # notebook PROY: correccion + mejora + exportacion
|   |-- PROY_TD_Grupo9_ML.ipynb
|   |-- 01_construir_dataset.py # dataset desde polleria_db.sql
|   |-- _generar_notebook.py    # genera el .ipynb (fuente editable del notebook)
|   |-- data/ fig/ model/
|   `-- requirements.txt
|-- polleria_db.sql             # base completa (NO se publica; .gitignore)
|-- polleria_borrar_tablas.sql  # borra todas las tablas y la vista
|-- polleria_vaciar_datos.sql   # deja la estructura sin datos de operacion
`-- CHANGELOG.md
```

## Base de datos en Aiven (rehacer desde cero)

`polleria_db.sql` borra y vuelve a crear las 20 tablas, la vista `vw_dataset_demanda_diaria` y carga los datos simulados (11-abr a 11-oct-2026, rotulados `origen = 'simulado'`) y el historial simulado hasta el viernes 04/12/2026 (corte del entrenamiento).

1. En la consola de Aiven > servicio MySQL > *Overview*, copiar **Host**, **Port**, **User** (`avnadmin`) y **Password**. Descargar el **CA certificate** (`ca.pem`) si se quiere verificar el certificado.
2. (Opcional, recomendado) Respaldo de lo que hay hoy:
   ```bash
   mysqldump -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED --set-gtid-purged=OFF polleria_db > respaldo_antes_proy.sql
   ```
3. Borrar todo lo existente:
   ```bash
   mysql -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED < polleria_borrar_tablas.sql
   ```
4. Crear todo de nuevo con los datos:
   ```bash
   mysql -h HOST -P PUERTO -u avnadmin -p --ssl-mode=REQUIRED --default-character-set=utf8mb4 < polleria_db.sql
   ```
   Al final imprime un resumen (4,543 ventas simuladas, 663 pedidos, 233 cajas, ultima venta = 2026-12-04, 6,207 filas del dataset del contrato).
5. En Render (servicio `polleria-api`) revisar `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE=polleria_db`, `MYSQL_SSL=true` y redeplegar (*Manual Deploy > Deploy latest commit*). Importante: primero la base y despues el backend, porque el codigo nuevo usa la columna `ventas.origen` y la tabla `predicciones`.
6. Comprobar `https://<backend>.onrender.com/api/health` → debe mostrar `modelo.cargado: true` y la version.

Con DBeaver o MySQL Workbench tambien funciona: abrir el archivo y ejecutarlo como script completo.

**Datos hasta el viernes 04/12/2026**: estan escritos fila por fila dentro de `polleria_db.sql` (seccion `HISTORIAL SIMULADO DEL 12-10-2026 AL 04-12-2026`, desde la linea ~16155): caja (54), egresos (58), ventas (1,030), detalle (2,209) y pedidos (149). No son copias ni datos al azar sin control: cada dia tiene su propia cantidad de tickets (Poisson segun el dia de la semana) y cada ticket es una canasta real del semestre con la hora variada; semilla fija 42. La numeracion continua la de la base (B-, F-, T-, PED-) y no hay textos que los distingan en pantalla; internamente quedan con `origen = simulado`. No hace falta ejecutar nada despues de importar. Para regenerarlo hasta otra fecha:
```bash
cd PROY
python 02_generar_historial.py ../polleria_db.sql AAAA-MM-DD
python 01_construir_dataset.py ../polleria_db.sql data AAAA-MM-DD
jupyter nbconvert --to notebook --execute --inplace PROY_TD_Grupo9_ML.ipynb
```

**Para operar con datos reales** (sin los simulados): `polleria_vaciar_datos.sql` vacia ventas, caja, pedidos, clientes, etc., conserva usuarios, configuracion y catalogo, y deja `origen_ventas_nuevas = real`.

> `polleria_db.sql` no se sube a GitHub (Ley N.° 29733). Los usuarios tienen contraseñas rotadas en el PROY (solo se guarda el hash). Las credenciales las entrega el equipo por un canal privado; las del usuario **evaluador** estan en el informe final.

## Instalacion local

```bash
cd server && npm install
cd ../client && npm install
mysql -u root -p --default-character-set=utf8mb4 < polleria_db.sql
```

`server/.env` (ver `server/.env.example`):

```env
PORT=3001
DB_HOST=localhost
DB_PORT=3306
DB_NAME=polleria_db
DB_USER=root
DB_PASSWORD=
JWT_SECRET=clave_segura_para_desarrollo
JWT_EXPIRES=24h
```

Ejecucion: `cd server && npm run dev` (http://localhost:3001) y `cd client && npm run dev` (http://localhost:5173).

Pruebas del modelo en el backend: `cd server && npm test`.

## Modelo de demanda (PROY)

### Reentrenar / reproducir
```bash
cd PROY
pip install -r requirements.txt
python 01_construir_dataset.py ../polleria_db.sql data 2026-12-04   # dataset del contrato (igual a APF3) + dataset final hasta el corte
python _generar_notebook.py                                 # solo si se edito el generador
jupyter nbconvert --to notebook --execute --inplace PROY_TD_Grupo9_ML.ipynb
cd ../server && npm test                                    # paridad del JSON exportado
```
El notebook escribe `server/src/ml/modelo_demanda.json` y `server/test/fixtures_paridad.json`. Al cambiar el modelo cambia la version (hash).

### Como se usa dentro del sistema
- **POS**: al registrar una venta, el backend predice la demanda de mañana de los productos vendidos (si estan entre los 12 del modelo) y el POS muestra "preparar N u.".
- **Demanda (IA)** (`/demanda`, administrador y cajero): compra sugerida de los 12 productos para la fecha elegida, con rango probable al 80 %, probabilidad de cubrir la demanda, stock y aviso de reposicion; formulario "Probar una prediccion"; configuracion; registro de predicciones (administrador).
- Cada prediccion queda en la tabla `predicciones` (entrada, salida, probabilidad, version, latencia, fecha-hora).

### API `/api/ml`
| Metodo y ruta | Rol | Uso |
|---|---|---|
| `GET /estado` | autenticado | version, productos y configuracion |
| `POST /prediccion` `{fecha, producto_id, [unidades_ayer, unidades_hace_7_dias, media_7_dias, media_14_dias]}` | admin, cajero | prediccion de un producto (400 entrada invalida, 422 producto fuera del modelo) |
| `GET /compra-sugerida?fecha=AAAA-MM-DD` | admin, cajero | los 12 productos |
| `GET /predicciones?limite=50` | admin | registro consultable |
| `GET /dataset.csv?origen=real\|simulado` | admin | vista del contrato de datos |
| `GET /registros-reales.csv` | admin | filas `origen = real` con sus variables → `PROY/data/registros_reales.csv` |

### Configuracion (tabla `configuracion`, editable en Demanda (IA))
| Clave | Por defecto | Para que |
|---|---|---|
| `ml_activo` | `true` | `false` simula el modelo caido → regla de respaldo |
| `ml_timeout_ms` | `1500` | limite de espera de la inferencia |
| `ml_simular_demora_ms` | `0` | `3000` demuestra el tiempo agotado |
| `ml_modo_compra` | `costo` | `redondeo` = regla de APF3 |
| `ml_margen_extra` | `0` | unidades extra que decide la propietaria |
| `origen_ventas_nuevas` | `prueba` | `real` cuando la polleria opera el sistema |

### Degradacion controlada
| Situacion | Que ve el usuario | Decision |
|---|---|---|
| Campos vacios o formato incorrecto | mensaje claro (400) | no se predice |
| Producto fuera de los 12 | mensaje (422) | usar la media de 7 dias |
| Modelo desactivado / no cargado | aviso amarillo "Regla de respaldo" | media movil de 7 dias |
| Modelo tarda mas del limite | aviso "no respondio en 1500 ms" | media movil de 7 dias |
| < 7 dias con ventas en los ultimos 14 | aviso de historial insuficiente | promedio historico del producto |
| Prediccion o entrada fuera de rango | chip rojo "Fuera de rango" | valor acotado y decision a la propietaria |
| Backend dormido (Render gratuito) | "El servidor no responde..." | reintentar en ~1 min; plan B: capturas y log |

## Guion de demo (sustentacion)
1. Despertar el backend 5 minutos antes con `/api/health` (Render gratuito se suspende).
2. Ingresar con el usuario evaluador → Caja → abrir caja.
3. POS → vender 1 "Oferta Paukeñito" + 1 "Inca Kola 500 ml" → aparece la demanda de mañana (escenario a).
4. Demanda (IA) → tabla de compra sugerida; registro de predicciones con la venta recien hecha.
5. "Probar una prediccion" con fecha `02/12/2026` → error claro (escenario b). Con datos a mano de 300 u. → "Fuera de rango".
6. Configuracion → Modelo "Desactivado" → la tabla pasa a "Regla simple" (servicio caido). Volver a "Activo".

## Rutas principales del backend

```text
/api/auth /api/productos /api/categorias /api/clientes /api/proveedores /api/ventas /api/caja
/api/pedidos /api/compras /api/reportes /api/usuarios /api/configuracion /api/logs
/api/promociones /api/crm /api/ml /api/health
```

## Pendientes declarados (estado real)
- **Registros reales**: el dataset sigue 100 % simulado. La condicion 5 pide >= 30 registros reales anonimizados con autorizacion de la propietaria. El sistema ya los rotula (`origen = real`) y los exporta (`/api/ml/registros-reales.csv`); el notebook los contrasta caso por caso si existe `PROY/data/registros_reales.csv`.
- Validacion con la MiPYME (acta, captura fechada o video) y antes/despues de los indicadores de APF1 medidos con la propietaria.
- Mapa de delivery (US11) y registro sin conexion (US13).
- Limpiar del historial de Git los archivos sensibles que estuvieron publicados (`.env`, respaldo de la base).

## Notas

- No subir `node_modules/`, `server/.env` ni `polleria_db.sql`.
- Si el puerto `5173` o `3001` esta ocupado, cambiarlo en `client/vite.config.js` o `server/.env`.
