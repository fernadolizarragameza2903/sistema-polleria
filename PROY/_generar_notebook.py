"""Genera PROY_TD_Grupo9_ML.ipynb (celdas de texto y codigo). Ejecutar luego con:
    jupyter nbconvert --to notebook --execute --inplace PROY_TD_Grupo9_ML.ipynb
"""
import nbformat as nbf

C = []
def md(s): C.append(nbf.v4.new_markdown_cell(s.strip("\n")))
def code(s): C.append(nbf.v4.new_code_cell(s.strip("\n")))

md(r"""
# PROY · Corrección, mejora y reentrenamiento del modelo de demanda · Paukeñito Pollos & Parrillas
**Curso:** Innovación y Transformación Digital (UTP, sección 35024) · **Grupo 9** · Proyecto Final (semana 17)

Este notebook **continúa** el de APF3 (`../APF3/APF3_TD_Grupo9_ML_Innovacion.ipynb`) y lo corrige antes de mejorarlo:

| Paso | Qué se hace | Sección |
|---|---|---|
| 2a | Ficha de coherencia de 7 criterios re-ejecutada en código | 2 |
| 2a | Tabla de corrección de APF3 (observación → corrección → evidencia) | 3 |
| 2a | Partición fija, selección de productos solo con entrenamiento, CV cronológica corregida, línea base explícita | 4–6 |
| 2b | Ciclo de mejora: (a) variables de negocio, (c) cambio de algoritmo, (d) umbral de compra según el costo de los errores | 7 |
| 2b | Comparación línea base → APF3 entregado → APF3 corregido → PROY (test usado una sola vez) | 8 |
| 2b | Modelo servido: exportación joblib + JSON para el backend, versión, esquema y paridad | 10 |

`random_state = 42` en todo el notebook. Dependencias en `requirements.txt`.
""")

code(r"""
# Dependencias (ver requirements.txt). En Colab: !pip install -q pandas numpy scikit-learn matplotlib joblib
import hashlib, json, os, warnings, datetime as dt
import joblib
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import PoissonRegressor, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
warnings.filterwarnings("ignore")

SEED = 42
np.random.seed(SEED)
for carpeta in ["data", "fig", "model"]:
    os.makedirs(carpeta, exist_ok=True)
print("pandas", pd.__version__, "| numpy", np.__version__, "| scikit-learn", sklearn.__version__)
""")

md("## 1. Dataset final y trazabilidad")
code(r"""
# Ambos archivos salen de 01_construir_dataset.py (vista vw_dataset_demanda_diaria del MVP):
#  - dataset_demanda_diaria_final.csv: dataset FINAL, hasta el viernes previo a la prueba del sistema (FECHA_CORTE),
#    con el historial simulado que trae polleria_db.sql (generado con 02_generar_historial.py, semilla 42).
#  - raw: el periodo del contrato (12/04-11/10), sobre el que se hace la comparacion APF3 -> PROY con la MISMA particion.
raw_final = pd.read_csv("data/dataset_demanda_diaria_final.csv", parse_dates=["fecha"])
FECHA_CORTE = str(raw_final.fecha.max().date())
raw = raw_final[(raw_final.fecha >= "2026-04-12") & (raw_final.fecha <= "2026-10-11")].reset_index(drop=True)
assert len(raw) == len(pd.read_csv("data/dataset_demanda_diaria.csv")), "El periodo del contrato debe ser identico al de APF3"
print("Dataset final:", raw_final.shape, "| hasta", FECHA_CORTE, "| periodo del contrato (comparacion):", raw.shape)
costos = pd.read_csv("data/productos_costos.csv").set_index("producto_id")
print(raw.shape)
print("Origen:", raw["origen"].value_counts().to_dict())
print("Periodo:", raw.fecha.min().date(), "->", raw.fecha.max().date(), "| dias con ventas:", raw.fecha.nunique(),
      "| productos:", raw.producto_id.nunique())

# Registros reales (condicion 5): NO entran al entrenamiento; solo se usan para contrastar el modelo ya entrenado.
RUTA_REALES = "data/registros_reales.csv"
reales = pd.read_csv(RUTA_REALES, parse_dates=["fecha"]) if os.path.exists(RUTA_REALES) else None
n_reales = 0 if reales is None else len(reales)
print("Registros reales disponibles para contraste:", n_reales,
      "" if n_reales else "-> se declara en la tabla de trazabilidad (causa y evidencia).")
""")

code(r"""
traz = pd.DataFrame([
 ["Volumen", "Minimo 100 filas y 4 semanas", f"{len(raw_final):,} filas hasta el {FECHA_CORTE} ({raw_final.fecha.nunique()} dias); {len(raw):,} en el periodo del contrato",
  "Se cumple. El periodo del contrato es identico a APF3; del 12/10 al corte se agrega historial simulado (remuestreo de tickets del semestre base, semilla 42)"],
 ["Campos", "fecha, dia_semana, producto_id, producto, tipo_venta, unidades_vendidas, monto_vendido",
  ", ".join(raw.columns), "Se mantienen origen (real|simulado) y categoria"],
 ["Particion", "Temporal: train <=30/08, val 31/08-20/09, test 21/09-11/10", "La misma", "Sin cambio (misma particion que APF3)"],
 ["Privacidad", "Sin datos personales", "Sin nombre, DNI, telefono ni direccion", "Sin cambio; agregado por producto-dia"],
 ["Registros reales", "No exigidos en APF2", f"{n_reales} con origen = real",
  "Minimo exigido 30. " + ("Cumplido." if n_reales >= 30 else "NO alcanzado: se declara la causa en el informe (Tabla 7) y se deja el contraste caso por caso listo en la seccion 9.")],
], columns=["Elemento", "Contrato APF2", "Dataset final PROY", "Cambio / justificacion"])
traz.to_csv("data/tabla_trazabilidad_proy.csv", index=False); print(traz.to_string(index=False))
""")

md(r"""
## 2. Ficha de coherencia: los 7 criterios re-ejecutados en código
Cada criterio tiene una **regla verificable** y un `assert`; si alguno falla, el notebook se detiene (requisito de entrada del Paso 2b).
""")
code(r"""
ESPECIALES = pd.to_datetime(["2026-05-10",   # Dia de la Madre
                             "2026-06-21",   # Dia del Padre
                             "2026-07-19",   # Dia del Pollo a la Brasa (3er domingo de julio)
                             "2026-07-28", "2026-07-29"])  # Fiestas Patrias
rf = raw_final   # la ficha se ejecuta sobre el dataset FINAL
ficha = []
# 1. Escala del negocio: tienda unica de 8 colaboradores -> venta diaria en un rango plausible
monto_dia = rf.groupby("fecha").monto_vendido.sum(); u_dia = rf.groupby("fecha").unidades_vendidas.sum()
c1 = 300 <= monto_dia.mean() <= 3000 and monto_dia.max() < 10000
ficha.append(["1. Escala del negocio", "Venta media diaria entre S/ 300 y S/ 3,000 y ningun dia > S/ 10,000",
              f"Media S/ {monto_dia.mean():,.0f} (min {monto_dia.min():,.0f}, max {monto_dia.max():,.0f}); {u_dia.mean():.0f} u./dia; ~S/ {monto_dia.mean()*30:,.0f}/mes", c1])
# 2. Rangos y unidades
viol = int(((rf.unidades_vendidas <= 0) | (rf.monto_vendido <= 0) | (~rf.dia_semana.between(1, 7))).sum())
fut = int((rf.fecha > FECHA_CORTE).sum()); nul = int(rf.isna().sum().sum())
precio_impl = rf.monto_vendido / rf.unidades_vendidas
fuera_precio = int((~precio_impl.between(0.5, 200)).sum())
c2 = viol == 0 and fut == 0 and nul == 0 and fuera_precio == 0
ficha.append(["2. Rangos y unidades", "0 violaciones de rango, 0 nulos, 0 fechas futuras, precio implicito S/ 0.5-200",
              f"Violaciones {viol}; nulos {nul}; futuras {fut}; precio fuera de rango {fuera_precio}", c2])
# 3. Consistencia logica y temporal
dup = int(rf.duplicated(["fecha", "producto_id", "tipo_venta", "origen"]).sum())
chk_dia = int((((rf.fecha.dt.dayofweek + 1) % 7 + 1) != rf.dia_semana).sum())
tipos_ok = set(rf.tipo_venta.unique()) <= {"local", "llevar", "delivery"}
c3 = dup == 0 and chk_dia == 0 and tipos_ok
ficha.append(["3. Consistencia logica y temporal", "0 duplicados de grano, dia_semana coherente, tipos de venta permitidos",
              f"Duplicados {dup}; dia_semana incoherente {chk_dia}; tipos {sorted(rf.tipo_venta.unique())}", c3])
# 4. Relaciones plausibles: fin de semana > lun-jue y fechas especiales > dias normales, sin picos absurdos
por_dia = u_dia.to_frame("u").assign(d=lambda t: t.index.dayofweek)
dom = por_dia[por_dia.d == 6].u.mean(); lab = por_dia[por_dia.d.isin([0, 1, 2, 3])].u.mean()
u_esp = por_dia.loc[por_dia.index.isin(ESPECIALES), "u"].mean(); u_nor = por_dia.loc[~por_dia.index.isin(ESPECIALES), "u"].mean()
c4 = dom > lab and 1.0 < u_esp / u_nor < 3.0
ficha.append(["4. Relaciones plausibles", "Domingo > lun-jue; fecha especial entre 1x y 3x un dia normal",
              f"Domingo {dom:.0f} vs lun-jue {lab:.0f} u./dia; especiales {u_esp:.0f} vs normales {u_nor:.0f} ({u_esp/u_nor:.2f}x)", c4])
# 6. Coherencia con el Contrato de Datos (APF2)
cols_apf2 = {"fecha", "dia_semana", "producto_id", "producto", "tipo_venta", "unidades_vendidas", "monto_vendido"}
semanas = (rf.fecha.max() - rf.fecha.min()).days / 7
c6 = cols_apf2.issubset(rf.columns) and len(rf) >= 100 and semanas >= 4
ficha.append(["6. Coherencia con el Contrato de Datos", "Campos del contrato presentes, >= 100 filas y >= 4 semanas",
              f"Campos OK={cols_apf2.issubset(rf.columns)}; {len(rf):,} filas; {semanas:.1f} semanas", c6])
# 7. Mezcla real + simulado: rotulo valido y los reales fuera del entrenamiento
c7 = set(rf.origen.unique()) <= {"real", "simulado"} and (rf.origen == "real").sum() == 0
ficha.append(["7. Mezcla real + simulado", "Origen solo real|simulado; los reales (condicion 5) no entran al entrenamiento",
              f"Entrenamiento: {rf.origen.value_counts().to_dict()}; reales para contraste: {n_reales}", c7])
print("Criterios 1-4, 6 y 7 evaluados; el 5 (senal) se evalua en la celda siguiente.")
""")

code(r"""
# 5. Senal ni nula ni perfecta: se mide SOLO con train -> validacion (el test no se toca)
_top = raw[raw.fecha <= "2026-08-30"].groupby("producto_id").unidades_vendidas.sum().nlargest(12).index
_p = raw[raw.producto_id.isin(_top)].groupby(["fecha", "producto_id"]).unidades_vendidas.sum().unstack(fill_value=0) \
        .reindex(pd.date_range("2026-04-12", "2026-10-11"), fill_value=0)
_f = pd.concat([pd.DataFrame({"fecha": _p.index, "pid": c, "y": _p[c].values, "m7": _p[c].shift(1).rolling(7).mean().values,
                              "l7": _p[c].shift(7).values}) for c in _p.columns]).dropna()
_f = pd.get_dummies(_f.assign(dow=_f.fecha.dt.dayofweek.astype(str), pid=_f.pid.astype(str)), columns=["dow", "pid"], dtype=float)
_tr, _va = _f[_f.fecha <= "2026-08-30"], _f[(_f.fecha > "2026-08-30") & (_f.fecha <= "2026-09-20")]
_X = [c for c in _f.columns if c not in ("fecha", "y")]
r2_val = r2_score(_va.y, Ridge(alpha=10).fit(_tr[_X], _tr.y).predict(_va[_X]))
c5 = 0.02 < r2_val < 0.98
ficha.insert(4, ["5. Senal ni nula ni perfecta", "R2 en validacion de un modelo simple entre 0.02 y 0.98",
                 f"R2 validacion = {r2_val:.3f} (senal presente pero debil; no hay fuga ni simulacion trivial)", c5])
ficha_df = pd.DataFrame(ficha, columns=["Criterio", "Regla verificable", "Resultado PROY", "Cumple"])
ficha_df.to_csv("data/ficha_coherencia_proy.csv", index=False)
print(ficha_df.to_string(index=False))
assert ficha_df.Cumple.all(), "La ficha de coherencia NO cumple los 7 criterios: el Paso 2b no se califica"
print("\nFICHA DE COHERENCIA: 7/7 criterios cumplidos -> requisito de entrada del Paso 2b satisfecho")
""")

md(r"""
## 3. Tabla de corrección de APF3 (Paso 2a)
Observaciones de la retroalimentación de APF3 (debilidades en la **justificación del modelo** y en la **coherencia de los datos generados**, más las condiciones de la consigna del PROY: pipeline sin fuga y línea base explícita) y lo que el equipo encontró al auditar su propio notebook.
""")
code(r"""
correcciones = pd.DataFrame([
 [1, "Coherencia de los datos generados", "Los 7 criterios se re-ejecutan con reglas verificables y assert (antes 6 criterios descriptivos, sin umbral y el 5 se evaluaba con el test)",
     "Seccion 2: ficha_coherencia_proy.csv, 7/7 cumplidos"],
 [2, "Pipeline sin fuga: seleccion de los 12 productos", "Los 12 productos se eligen solo con datos de entrenamiento (APF3 usaba todo el periodo, incluido el test)",
     "Seccion 4: assert de que la lista no cambia"],
 [3, "Pipeline sin fuga: validacion cruzada 'temporal'", "En APF3 las filas estaban ordenadas por producto y TimeSeriesSplit cortaba por bloques de producto, no por fecha. Se ordena por fecha y se verifica que cada pliegue valida solo dias posteriores",
     "Seccion 4: tabla de pliegues con fechas; seccion 6: nuevo alpha"],
 [4, "Justificacion del modelo elegido", "Los 3 algoritmos de APF3 y la media historica por producto compiten en la misma validacion; todos los candidatos se reentrenan igual (train+val) antes del test",
     "Seccion 6: seleccion_validacion_proy.csv"],
 [5, "Linea base explicita", "Se declara la regla que hoy usa el MVP (media movil de 7 dias) y el Dummy (media de entrenamiento) en todas las tablas",
     "Secciones 5 y 8"],
 [6, "Comparacion justa con el test una sola vez", "Bandera TEST_USADO con assert; ninguna decision posterior usa el test",
     "Seccion 8"],
], columns=["N", "Observacion", "Correccion aplicada", "Evidencia"])
correcciones.to_csv("data/tabla_correccion_apf3.csv", index=False); print(correcciones.to_string(index=False))
""")

md("## 4. Tabla de modelado y partición (corregidas)")
code(r"""
TRAIN_FIN, VAL_FIN = "2026-08-30", "2026-09-20"
TOP_APF3 = [3, 4, 6, 7, 10, 59, 93, 94, 95, 100, 101, 103]          # lista usada en APF3 (todo el periodo)
top = raw[raw.fecha <= TRAIN_FIN].groupby("producto_id").unidades_vendidas.sum().nlargest(12).index  # CORRECCION 2
assert sorted(top) == TOP_APF3, "La seleccion con solo entrenamiento cambia la lista de productos"
print("Productos elegidos solo con entrenamiento:", sorted(top), "(identicos a APF3: la fuga no altero la lista)")
nombres = raw.drop_duplicates("producto_id").set_index("producto_id")["producto"]
categorias = raw.drop_duplicates("producto_id").set_index("producto_id")["categoria"]

dias = pd.date_range("2026-04-12", "2026-10-11")
panel = (raw[raw.producto_id.isin(top)].groupby(["fecha", "producto_id"]).unidades_vendidas.sum()
         .unstack(fill_value=0).reindex(dias, fill_value=0))
tot_tienda = panel.sum(axis=1)
frames = []
for pid in panel.columns:
    s = panel[pid]
    f = pd.DataFrame({"fecha": panel.index, "producto_id": pid, "y": s.values})
    f["lag_1"] = s.shift(1).values
    f["lag_7"] = s.shift(7).values
    f["media_7"] = s.shift(1).rolling(7).mean().values
    f["media_14"] = s.shift(1).rolling(14).mean().values
    # variables candidatas de la linea de mejora (a) -- todas con informacion hasta el dia anterior
    f["lag_14"] = s.shift(14).values
    f["media_28"] = s.shift(1).rolling(28).mean().values
    f["media_mismo_dia_4"] = ((s.shift(7) + s.shift(14) + s.shift(21) + s.shift(28)) / 4).values
    frames.append(f)
d = pd.concat(frames, ignore_index=True)
d["dia_semana"] = d.fecha.dt.dayofweek.astype(str)
d["fin_de_semana"] = d.fecha.dt.dayofweek.isin([5, 6]).astype(int)
d["fecha_especial"] = d.fecha.isin(ESPECIALES).astype(int)
d["vispera_especial"] = d.fecha.isin(ESPECIALES - pd.Timedelta(days=1)).astype(int)
d["quincena"] = d.fecha.dt.day.isin([15, 16, 30, 31, 1]).astype(int)
d["tienda_media_7"] = d.fecha.map(tot_tienda.shift(1).rolling(7).mean())
d["producto_id"] = d.producto_id.astype(str)
d["origen"] = "simulado"
# Mismas filas que APF3 (se descartan las 14 primeras fechas). Las variables de 28 dias se rellenan con la de 14
# para no perder filas y mantener la MISMA particion en todas las comparaciones.
d = d.dropna(subset=["lag_1", "lag_7", "media_7", "media_14"]).copy()
d["media_28"] = d.media_28.fillna(d.media_14); d["media_mismo_dia_4"] = d.media_mismo_dia_4.fillna(d.lag_7)
d["lag_14"] = d.lag_14.fillna(d.lag_7)
d = d.sort_values(["fecha", "producto_id"]).reset_index(drop=True)                   # CORRECCION 3: orden cronologico
assert d.fecha.is_monotonic_increasing

# Control de fuga: lag_1 es exactamente la demanda real del dia anterior
ayer = panel.shift(1).stack().rename("ayer").reset_index().rename(columns={"level_0": "fecha"})
ayer.columns = ["fecha", "producto_id", "ayer"]; ayer["producto_id"] = ayer.producto_id.astype(str)
chk = d.merge(ayer, on=["fecha", "producto_id"]); assert (chk.lag_1 == chk.ayer).all() and len(chk) == len(d)
print("Control de fuga OK. Filas de modelado:", len(d))

tr = d[d.fecha <= TRAIN_FIN]; va = d[(d.fecha > TRAIN_FIN) & (d.fecha <= VAL_FIN)]; te = d[d.fecha > VAL_FIN]
print(f"train {len(tr)} ({tr.fecha.min().date()} a {tr.fecha.max().date()}) | val {len(va)} | test {len(te)}")
assert (len(va), len(te)) == (252, 252), "La particion debe ser la misma de APF3"

cv = TimeSeriesSplit(n_splits=4)
pliegues = [[k + 1, tr.fecha.iloc[a].min().date(), tr.fecha.iloc[a].max().date(), tr.fecha.iloc[b].min().date(), tr.fecha.iloc[b].max().date()]
            for k, (a, b) in enumerate(cv.split(tr))]
pl = pd.DataFrame(pliegues, columns=["pliegue", "ajuste_desde", "ajuste_hasta", "valida_desde", "valida_hasta"])
print(pl.to_string(index=False))
assert all(r.ajuste_hasta <= r.valida_desde for r in pl.itertuples()), "Un pliegue valida con dias anteriores al ajuste"
pl.to_csv("data/pliegues_cv.csv", index=False)
""")

md("## 5. Línea base explícita")
code(r"""
NUM = ["lag_1", "lag_7", "media_7", "media_14"]; BIN = ["fin_de_semana", "fecha_especial"]; CAT = ["dia_semana", "producto_id"]
FEATS = NUM + BIN + CAT
def mets(y, p): return dict(MAE=mean_absolute_error(y, p), RMSE=mean_squared_error(y, p) ** .5, R2=r2_score(y, p))
def prep(num, b, c, escalar=True):
    return ColumnTransformer([("num", StandardScaler() if escalar else "passthrough", num), ("bin", "passthrough", b),
                              ("cat", OneHotEncoder(handle_unknown="ignore"), c)])
base_ma7 = lambda X: X["media_7"].values                                      # regla que hoy usa el MVP
dummy = Pipeline([("p", prep(NUM, BIN, CAT, False)), ("m", DummyRegressor(strategy="mean"))]).fit(tr[FEATS], tr.y)
media_prod_tr = tr.groupby("producto_id").y.mean()
base_prod = lambda X, ref=media_prod_tr: X["producto_id"].map(ref).values      # media historica por producto
lb = pd.DataFrame({"Media movil 7 dias (regla del MVP)": mets(va.y, base_ma7(va)),
                   "Dummy: media de entrenamiento": mets(va.y, dummy.predict(va[FEATS])),
                   "Media historica por producto": mets(va.y, base_prod(va))}).T.round(3)
print("VALIDACION"); print(lb.to_string())
""")

md("## 6. Modelo de APF3 corregido (misma familia de algoritmos y grilla, CV cronológica)")
code(r"""
espacios = {
  "Ridge": (Pipeline([("p", prep(NUM, BIN, CAT)), ("m", Ridge(random_state=SEED))]), {"m__alpha": [1, 10, 50, 100, 300, 1000]}),
  "Random Forest": (Pipeline([("p", prep(NUM, BIN, CAT, False)), ("m", RandomForestRegressor(n_estimators=300, random_state=SEED, n_jobs=-1))]),
                    {"m__max_depth": [2, 3, 5, 8], "m__min_samples_leaf": [5, 10, 20, 40]}),
  "Gradient Boosting": (Pipeline([("p", prep(NUM, BIN, CAT, False)), ("m", GradientBoostingRegressor(random_state=SEED, subsample=0.8))]),
                        {"m__n_estimators": [50, 100, 200], "m__learning_rate": [0.01, 0.03, 0.1], "m__max_depth": [1, 2, 3]}),
}
cand, filas = {}, []
for nombre, (pipe, grid) in espacios.items():
    gs = GridSearchCV(pipe, grid, cv=cv, scoring="neg_mean_absolute_error", n_jobs=-1).fit(tr[FEATS], tr.y)
    cand[nombre] = (gs.best_estimator_, FEATS)
    mva = mets(va.y, gs.predict(va[FEATS]))
    filas.append([nombre, "APF3 corregido", str(gs.best_params_), -gs.best_score_, gs.cv_results_["std_test_score"][gs.best_index_], mva["MAE"], mva["R2"]])
filas.append(["Media historica por producto", "Referencia", "-", np.nan, np.nan, mets(va.y, base_prod(va))["MAE"], mets(va.y, base_prod(va))["R2"]])
sel = pd.DataFrame(filas, columns=["Modelo", "Grupo", "Hiperparametros", "MAE_CV_train", "DE_CV", "MAE_val", "R2_val"])
print(sel.round(3).to_string(index=False))
ELEGIDO_APF3C = sel[sel.Grupo == "APF3 corregido"].sort_values("MAE_val").Modelo.iloc[0]
print("\nAPF3 corregido -> elegido por validacion:", ELEGIDO_APF3C)
print("APF3 entregado tenia Ridge alpha=100 elegido con la CV mal ordenada; ahora:", cand["Ridge"][0].get_params()["m__alpha"])
""")

md(r"""
## 7. Paso 2b · Ciclo de mejora sobre el modelo corregido
Tres líneas, **todas decididas solo con validación**:

* **(a) Variables de negocio**: promedio del mismo día de la semana de las últimas 4 semanas (la cocina planifica por día de semana), media de 28 días, rezago de 14 días, víspera de fecha especial, quincena/fin de mes (día de pago) y nivel de la tienda en la última semana.
* **(c) Cambio de algoritmo**: regresión de Poisson (la demanda es un conteo) y *Histogram Gradient Boosting* con pérdida de Poisson.
* **(d) Umbral de decisión según el costo de los errores**: el modelo predice unidades, pero lo que la cocina ejecuta es **cuántas preparar/comprar**. APF3 redondeaba hacia arriba. Aquí la cantidad sugerida es `ceil(predicción + margen_p)` y el margen de cada producto sale de la regla del vendedor de periódicos (*newsvendor*): nivel de servicio = costo de faltar / (costo de faltar + costo de sobrar), con costos del catálogo del MVP.

**Espacio de búsqueda declarado**: Ridge α ∈ {1, 10, 50, 100, 300, 1000}; Poisson α ∈ {0.001, 0.01, 0.1, 1}; HGB profundidad ∈ {2, 3}, tasa ∈ {0.03, 0.1}, iteraciones ∈ {100, 300}, hoja mínima ∈ {20, 50}. CV cronológica de 4 pliegues solo sobre entrenamiento.
""")
code(r"""
NUM_A = NUM + ["lag_14", "media_28", "media_mismo_dia_4", "tienda_media_7"]; BIN_A = BIN + ["vispera_especial", "quincena"]
FEATS_A = NUM_A + BIN_A + CAT
mejoras = {
  "(a) Ridge + variables de negocio": (Pipeline([("p", prep(NUM_A, BIN_A, CAT)), ("m", Ridge(random_state=SEED))]), {"m__alpha": [1, 10, 50, 100, 300, 1000]}, FEATS_A),
  "(c) Poisson": (Pipeline([("p", prep(NUM, BIN, CAT)), ("m", PoissonRegressor(max_iter=1000))]), {"m__alpha": [0.001, 0.01, 0.1, 1]}, FEATS),
  "(a)+(c) Poisson + variables de negocio": (Pipeline([("p", prep(NUM_A, BIN_A, CAT)), ("m", PoissonRegressor(max_iter=1000))]), {"m__alpha": [0.001, 0.01, 0.1, 1]}, FEATS_A),
  "(c) HistGradientBoosting (Poisson)": (Pipeline([("p", prep(NUM_A, BIN_A, CAT, False)), ("m", HistGradientBoostingRegressor(loss="poisson", random_state=SEED))]),
        {"m__max_depth": [2, 3], "m__learning_rate": [0.03, 0.1], "m__max_iter": [100, 300], "m__min_samples_leaf": [20, 50]}, FEATS_A),
}
filas2 = []
for nombre, (pipe, grid, F) in mejoras.items():
    gs = GridSearchCV(pipe, grid, cv=cv, scoring="neg_mean_absolute_error", n_jobs=-1).fit(tr[F], tr.y)
    cand[nombre] = (gs.best_estimator_, F)
    mva = mets(va.y, gs.predict(va[F]))
    filas2.append([nombre, "Mejora PROY", str(gs.best_params_), -gs.best_score_, gs.cv_results_["std_test_score"][gs.best_index_], mva["MAE"], mva["R2"]])
sel = pd.concat([sel, pd.DataFrame(filas2, columns=sel.columns)], ignore_index=True)
sel.to_csv("data/seleccion_validacion_proy.csv", index=False)
print(sel.round(3).to_string(index=False))
# Regla de decision declarada ANTES de ver resultados (parsimonia): una variante mas compleja se adopta solo si
# baja el MAE de validacion en al menos 1 % frente al modelo de APF3 corregido. Diferencias menores estan dentro
# del ruido (la desviacion estandar del MAE entre pliegues de la CV es ~0.07 unidades).
UMBRAL_MEJORA = 0.01
ref_apf3c = sel[(sel.Grupo == "APF3 corregido") & (sel.Modelo == ELEGIDO_APF3C)].MAE_val.iloc[0]
mej = sel[sel.Grupo == "Mejora PROY"].assign(mejora_rel=lambda t: 1 - t.MAE_val / ref_apf3c).sort_values("MAE_val")
print(mej[["Modelo", "MAE_val", "mejora_rel"]].round(4).to_string(index=False))
ganador = mej.iloc[0]
ELEGIDO = ganador.Modelo if ganador.mejora_rel >= UMBRAL_MEJORA else ELEGIDO_APF3C
print(f"\nAPF3 corregido ({ELEGIDO_APF3C}) MAE_val = {ref_apf3c:.3f} | mejor variante: {ganador.Modelo} ({ganador.MAE_val:.3f}, "
      f"{ganador.mejora_rel:.2%}) -> umbral {UMBRAL_MEJORA:.0%}")
print("DECISION:", ELEGIDO, "-" , "las lineas (a) y (c) no superan el umbral: se conserva el modelo corregido (mas simple, misma precision)"
      if ELEGIDO == ELEGIDO_APF3C else "se adopta la variante")
""")

code(r"""
# (d) Umbral de compra segun el costo de los errores (newsvendor), calculado con residuos de VALIDACION
mod_sel, F_SEL = cand[ELEGIDO]
res_val = (va.y - mod_sel.predict(va[F_SEL])).values                    # residuos del modelo entrenado solo con train
PERECIBLES_BEBIDA = {101, 103}                                          # chicha y limonada se preparan en el dia
def costos_producto(pid):
    precio, costo = costos.loc[pid, "precio"], costos.loc[pid, "precio_costo"]
    perecible = categorias[pid] != "Bebidas" or pid in PERECIBLES_BEBIDA
    c_falta = precio - costo                                            # margen que se deja de ganar
    c_sobra = costo if perecible else 0.10 * costo                      # merma (perecible) o costo de inventario (embotellado)
    return precio, costo, perecible, c_falta, c_sobra
umbral = []
for pid in sorted(top):
    precio, costo, perecible, cf, cs = costos_producto(pid)
    nivel = cf / (cf + cs)
    umbral.append([pid, nombres[pid], precio, costo, perecible, round(cf, 2), round(cs, 2), round(nivel, 3), float(np.quantile(res_val, nivel))])
umbral = pd.DataFrame(umbral, columns=["producto_id", "producto", "precio", "costo", "perecible", "costo_faltar", "costo_sobrar", "nivel_servicio", "margen"])
umbral.to_csv("data/umbral_costos.csv", index=False); print(umbral.round(3).to_string(index=False))
MARGEN = dict(zip(umbral.producto_id.astype(str), umbral.margen))
CF = dict(zip(umbral.producto_id.astype(str), umbral.costo_faltar)); CS = dict(zip(umbral.producto_id.astype(str), umbral.costo_sobrar))

def costo_regla(y, q, pids):
    y, q = np.asarray(y, float), np.asarray(q, float)
    cf = np.array([CF[p] for p in pids]); cs = np.array([CS[p] for p in pids])
    return cf * np.maximum(y - q, 0) + cs * np.maximum(q - y, 0)
def q_redondeo(pred): return np.ceil(np.maximum(pred, 0))
def q_costo(pred, pids): return np.ceil(np.maximum(np.asarray(pred) + np.array([MARGEN[p] for p in pids]), 0))
pv = mod_sel.predict(va[F_SEL])
val_cost = {"Regla MVP: ceil(media movil 7 d)": costo_regla(va.y, q_redondeo(va.media_7), va.producto_id).sum() / va.fecha.nunique(),
            "APF3: ceil(prediccion)": costo_regla(va.y, q_redondeo(pv), va.producto_id).sum() / va.fecha.nunique(),
            "PROY: ceil(prediccion + margen por costo)": costo_regla(va.y, q_costo(pv, va.producto_id), va.producto_id).sum() / va.fecha.nunique()}
print("\nCosto de los errores en VALIDACION (S/ por dia, 12 productos):", {k: round(v, 2) for k, v in val_cost.items()})
""")

md("## 8. Evaluación final en el conjunto de prueba (se usa **una sola vez**)")
code(r"""
TEST_USADO = False
assert not TEST_USADO
trva = pd.concat([tr, va]); media_prod_trva = trva.groupby("producto_id").y.mean()
dummy_f = clone(dummy).fit(trva[FEATS], trva.y)
finales = {k: clone(m).fit(trva[F], trva.y) for k, (m, F) in cand.items()}    # todos reentrenados igual (train+val)
APF3_ENTREGADO = dict(MAE=1.142, RMSE=1.540, R2=0.156)                          # metricas reportadas en APF3 (referencia)
filas = [["Linea base: media movil 7 dias (regla del MVP)", "Linea base", *mets(te.y, base_ma7(te)).values()],
         ["Dummy: media de entrenamiento", "Linea base", *mets(te.y, dummy_f.predict(te[FEATS])).values()],
         ["Media historica por producto", "Referencia", *mets(te.y, base_prod(te, media_prod_trva)).values()],
         ["APF3 entregado (Ridge alpha=100), metricas reportadas", "APF3 entregado", *APF3_ENTREGADO.values()]]
for k, m in finales.items():
    grupo = "APF3 corregido" if k in espacios else "Mejora PROY"
    filas.append([k + (" [SELECCIONADO]" if k == ELEGIDO else ""), grupo, *mets(te.y, m.predict(te[cand[k][1]])).values()])
TEST_USADO = True
comp = pd.DataFrame(filas, columns=["Modelo", "Grupo", "MAE", "RMSE", "R2"]).round(3)
comp.to_csv("data/comparacion_apf3_proy.csv", index=False); print(comp.to_string(index=False))
final, F_FINAL = finales[ELEGIDO], cand[ELEGIDO][1]
pred_te = np.maximum(final.predict(te[F_FINAL]), 0)
mae_ma7 = mets(te.y, base_ma7(te))["MAE"]; mae_fin = mets(te.y, pred_te)["MAE"]
print(f"\nModelo final: {ELEGIDO} | MAE test {mae_fin:.3f} vs linea base {mae_ma7:.3f} ({(mae_ma7-mae_fin)/mae_ma7:.1%}) "
      f"vs APF3 entregado {APF3_ENTREGADO['MAE']:.3f} ({(APF3_ENTREGADO['MAE']-mae_fin)/APF3_ENTREGADO['MAE']:.1%})")
assert mets(te.y, pred_te)["R2"] < 0.98
""")

code(r"""
# Metrica de negocio: costo de los errores de la decision de compra (S/ por dia), en el mismo test
n_d = te.fecha.nunique()
reglas = {"Regla MVP: ceil(media movil 7 d)": q_redondeo(te.media_7),
          "APF3: ceil(prediccion)": q_redondeo(pred_te),
          "PROY: ceil(prediccion + margen por costo)": q_costo(pred_te, te.producto_id)}
neg = []
for k, q in reglas.items():
    c = costo_regla(te.y, q, te.producto_id)
    falt = np.maximum(te.y.values - q, 0).sum(); sobr = np.maximum(q - te.y.values, 0).sum()
    cubre = (q >= te.y.values).mean()
    neg.append([k, c.sum() / n_d, falt / n_d, sobr / n_d, cubre])
neg = pd.DataFrame(neg, columns=["Regla de compra", "Costo S/ por dia", "Unidades faltantes por dia", "Unidades sobrantes por dia", "Demanda cubierta"])
neg.to_csv("data/costo_negocio_test.csv", index=False); print(neg.round(3).to_string(index=False))
# Intervalo de confianza por bootstrap de dias para el ahorro PROY vs APF3 y vs regla del MVP
c_by = {k: pd.Series(costo_regla(te.y, q, te.producto_id), index=te.index).groupby(te.fecha).sum().values for k, q in reglas.items()}
rng = np.random.default_rng(SEED); idx = [rng.choice(n_d, n_d) for _ in range(5000)]
kp, ka, km = list(reglas)[2], list(reglas)[1], list(reglas)[0]
for ref in (ka, km):
    dif = np.array([c_by[ref][i].mean() - c_by[kp][i].mean() for i in idx])
    print(f"Ahorro PROY vs {ref}: S/ {c_by[ref].mean() - c_by[kp].mean():.2f} por dia | IC95% [{np.percentile(dif, 2.5):.2f}, {np.percentile(dif, 97.5):.2f}] | P(ahorro>0)={(dif > 0).mean():.2f}")
""")

md("## 9. Análisis de errores y contraste con registros reales")
code(r"""
te2 = te.assign(pred=pred_te, error=te.y - pred_te, abs_err=(te.y - pred_te).abs(), producto=te.producto_id.astype(int).map(nombres))
fig, ax = plt.subplots(1, 3, figsize=(15, 4))
ax[0].scatter(te2.y, te2.pred, alpha=.5); lim = max(te2.y.max(), te2.pred.max()) + 1
ax[0].plot([0, lim], [0, lim], "r--"); ax[0].set_xlabel("real"); ax[0].set_ylabel("predicho"); ax[0].set_title("Predicho vs real (test)")
ax[1].hist(te2.error, bins=20, color="tab:purple", edgecolor="white"); ax[1].set_title("Residuos (real - predicho)")
neg.set_index("Regla de compra")["Costo S/ por dia"].plot.barh(ax=ax[2], color=["tab:gray", "tab:blue", "tab:green"])
ax[2].set_title("Costo de errores de compra (S/ por dia, test)"); ax[2].set_ylabel("")
plt.tight_layout(); plt.savefig("fig/proy_errores_y_costo.png", dpi=150); plt.close()
por_prod = te2.groupby("producto").agg(MAE=("abs_err", "mean"), media_real=("y", "mean")).round(2).sort_values("MAE", ascending=False)
print(por_prod.to_string()); por_prod.to_csv("data/error_por_producto.csv")

if reales is None or not len(reales):
    print("\nSin registros reales en data/registros_reales.csv: el contraste caso por caso queda pendiente y se declara en el informe.")
    print("Formato esperado: fecha, producto_id, unidades_vendidas, unidades_ayer, unidades_hace_7_dias, media_7_dias, media_14_dias, origen=real")
""")

code(r"""
# Contraste con registros reales (si existen). Cada fila trae las variables calculadas por el MVP (GET /api/ml/dataset?origen=real).
if reales is not None and len(reales):
    Xr = pd.DataFrame({"lag_1": reales.unidades_ayer, "lag_7": reales.unidades_hace_7_dias, "media_7": reales.media_7_dias,
                       "media_14": reales.media_14_dias, "fin_de_semana": reales.fecha.dt.dayofweek.isin([5, 6]).astype(int),
                       "fecha_especial": reales.fecha.isin(ESPECIALES).astype(int), "dia_semana": reales.fecha.dt.dayofweek.astype(str),
                       "producto_id": reales.producto_id.astype(str)})
    reales["predicho"] = np.maximum(final.predict(Xr[FEATS]), 0).round(2)
    reales["error_abs"] = (reales.unidades_vendidas - reales.predicho).abs().round(2)
    reales.to_csv("data/registros_reales_contraste.csv", index=False)
    print(reales[["fecha", "producto_id", "unidades_vendidas", "predicho", "error_abs"]].to_string(index=False))
    print(f"MAE sobre {len(reales)} reales = {reales.error_abs.mean():.3f} vs MAE test simulado = {mae_fin:.3f}")
""")

md(r"""
## 10. Reentrenamiento final hasta el corte (viernes previo a la prueba del sistema)
La comparación APF3 → PROY (sección 8) se hizo con la partición fija de APF3 y el test intacto. Una vez decidido el modelo, se **reentrena la misma especificación** (mismas variables, mismo α, mismo preprocesamiento) con **todos** los datos disponibles hasta `FECHA_CORTE`, para que el modelo servido conozca las semanas más recientes que también tendrá la base de datos. Este reentrenamiento no se usa para reportar métricas (no queda test fuera): las métricas válidas son las de la sección 8. Los márgenes de compra y los residuos se mantienen de validación.

**Límite declarado:** del 12/10 al corte el historial es simulado: cada día se arma remuestreando tickets reales del semestre base del mismo día de la semana (`02_generar_historial.py`, semilla 42) y es idéntico a lo que tiene la base tras importar `polleria_db.sql`. Sigue los patrones del semestre, así que no aporta información nueva sobre el negocio; su función es que las variables del día a predecir y el modelo estén alineados en el tiempo. El reentrenamiento con valor real llegará con ventas `origen = real`.
""")
code(r"""
panel_full = (raw_final[raw_final.producto_id.isin(top)].groupby(["fecha", "producto_id"]).unidades_vendidas.sum()
              .unstack(fill_value=0).reindex(pd.date_range("2026-04-12", FECHA_CORTE), fill_value=0))
fr = []
for pid in panel_full.columns:
    s_ = panel_full[pid]
    fr.append(pd.DataFrame({"fecha": panel_full.index, "producto_id": str(pid), "y": s_.values, "lag_1": s_.shift(1).values,
                            "lag_7": s_.shift(7).values, "media_7": s_.shift(1).rolling(7).mean().values,
                            "media_14": s_.shift(1).rolling(14).mean().values}))
d_full = pd.concat(fr, ignore_index=True).dropna()
d_full["dia_semana"] = d_full.fecha.dt.dayofweek.astype(str)
d_full["fin_de_semana"] = d_full.fecha.dt.dayofweek.isin([5, 6]).astype(int)
d_full["fecha_especial"] = d_full.fecha.isin(ESPECIALES).astype(int)
d_full = d_full.sort_values(["fecha", "producto_id"]).reset_index(drop=True)
# Las filas del periodo del contrato deben ser identicas a las usadas en la comparacion
_cmp = d_full[d_full.fecha <= "2026-10-11"][["fecha", "producto_id", "y"] + NUM].reset_index(drop=True)
assert np.allclose(_cmp[NUM + ["y"]].values, d[["fecha", "producto_id", "y"] + NUM].reset_index(drop=True)[NUM + ["y"]].values)
servido = clone(final).fit(d_full[F_FINAL], d_full.y)
print(f"Modelo servido: misma especificacion ({ELEGIDO}, alpha={servido.named_steps['m'].alpha}) reentrenada con {len(d_full):,} "
      f"producto-dias del {d_full.fecha.min().date()} al {d_full.fecha.max().date()}")
ult = d_full[d_full.fecha > "2026-10-11"]
print(f"Ajuste dentro de muestra en el historial agregado (no es una metrica de prueba): MAE {mean_absolute_error(ult.y, servido.predict(ult[F_FINAL])):.3f}")
""")

md("## 11. Modelo servido: exportación, versión, esquema JSON y paridad con el backend")
code(r"""
pre, reg = servido.named_steps["p"], servido.named_steps["m"]
assert isinstance(reg, Ridge), "La exportacion a JSON del backend esta implementada para el modelo lineal (Ridge)"
nombres_salida = list(pre.get_feature_names_out())
coef = dict(zip(nombres_salida, map(float, reg.coef_)))
sc = pre.named_transformers_["num"]
cols_tr = {n: list(c) for n, _, c in pre.transformers_ if n in ("num", "bin", "cat")}
NUM, BIN, CAT = cols_tr["num"], cols_tr["bin"], cols_tr["cat"]          # variables reales del modelo final
max_hist = {str(p): float(panel_full[p].max()) for p in panel_full.columns}
media_full = d_full.groupby("producto_id").y.mean()
ESPECIALES_SERVICIO = [str(x.date()) for x in ESPECIALES] + ["2027-05-09", "2027-06-20", "2027-07-18", "2027-07-28", "2027-07-29"]
art_json = {
    "nombre": "Prediccion de demanda diaria por producto - Paukenito",
    "algoritmo": f"Ridge (alpha={reg.alpha})", "random_state": SEED,
    "entrenado_con": f"{len(d_full)} producto-dias simulados del {d_full.fecha.min().date()} al {d_full.fecha.max().date()}",
    "fecha_corte_datos": FECHA_CORTE,
    "metricas_test": {"MAE": round(mae_fin, 3), "MAE_linea_base_ma7": round(mae_ma7, 3),
                      "nota": "particion fija de APF3 (test 21/09-11/10), antes del reentrenamiento final"},
    "variables": {"numericas": NUM, "binarias": BIN, "categoricas": CAT},
    "escalado": {"media": dict(zip(NUM, map(float, sc.mean_))), "escala": dict(zip(NUM, map(float, sc.scale_)))},
    "coeficientes": coef, "intercepto": float(reg.intercept_),
    "productos": {str(p): {"nombre": nombres[p], "categoria": categorias[p], "max_historico": max_hist[str(p)],
                           "media_historica": round(float(media_full[str(p)]), 4)} for p in sorted(top)},
    "fechas_especiales": ESPECIALES_SERVICIO,
    "umbral_compra": {"metodo": "newsvendor: ceil(prediccion + margen); margen = cuantil de residuos de validacion al nivel de servicio",
                      "margen": {k: round(v, 4) for k, v in MARGEN.items()},
                      "nivel_servicio": dict(zip(umbral.producto_id.astype(str), umbral.nivel_servicio.round(3)))},
    "residuos_validacion": sorted(round(float(r), 4) for r in res_val),
    "rango_valido": {"factor_max_historico": 2.0},
}
cuerpo = json.dumps({k: v for k, v in art_json.items()}, sort_keys=True, ensure_ascii=False)
art_json["version"] = f"PROY-{FECHA_CORTE}-{hashlib.sha256(cuerpo.encode()).hexdigest()[:8]}"
print("Version del modelo:", art_json["version"])

def predecir_json(a, x):
    # Replica exacta del calculo del backend (server/src/services/mlService.js)
    z = a["intercepto"]
    for v in a["variables"]["numericas"]:
        z += (x[v] - a["escalado"]["media"][v]) / a["escalado"]["escala"][v] * a["coeficientes"][f"num__{v}"]
    for v in a["variables"]["binarias"]:
        z += x[v] * a["coeficientes"][f"bin__{v}"]
    for v in a["variables"]["categoricas"]:
        z += a["coeficientes"].get(f"cat__{v}_{x[v]}", 0.0)
    return z
p_json = np.array([predecir_json(art_json, r) for r in d_full[F_FINAL].to_dict("records")])
dif = np.abs(p_json - servido.predict(d_full[F_FINAL])).max()
print(f"Paridad JSON vs pipeline scikit-learn en {len(d_full):,} filas: diferencia maxima = {dif:.2e}")
assert dif < 1e-9

for ruta in ["model/modelo_demanda_proy.json", "../server/src/ml/modelo_demanda.json"]:
    json.dump(art_json, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
joblib.dump({"pipeline": servido, "features": F_FINAL, "modelo": ELEGIDO, "version": art_json["version"], "random_state": SEED,
             "fecha_corte_datos": FECHA_CORTE, "margen": MARGEN, "productos": {int(p): nombres[p] for p in sorted(top)}},
            "model/modelo_demanda_proy.joblib")
joblib.dump({"pipeline": final, "features": F_FINAL, "modelo": ELEGIDO, "nota": "modelo evaluado en la seccion 8 (train+val hasta 20/09)"},
            "model/modelo_demanda_proy_evaluado.joblib")
# Casos de prueba de paridad para el backend (node --test)
_fx = d_full[F_FINAL].tail(30)
fx = _fx.assign(esperado=servido.predict(_fx))
fx.to_json("../server/test/fixtures_paridad.json", orient="records", indent=1)
print("Exportado: model/modelo_demanda_proy.joblib, model/modelo_demanda_proy.json y server/src/ml/modelo_demanda.json")
""")

code(r"""
# Esquema JSON de entrada y salida del endpoint POST /api/ml/prediccion y ejemplo con un registro nuevo
esquema = {
  "entrada": {"fecha": "YYYY-MM-DD (dia a predecir)", "producto_id": "entero, uno de " + str(sorted(int(p) for p in top))},
  "entrada_avanzada_opcional": {"unidades_ayer": ">= 0", "unidades_hace_7_dias": ">= 0", "media_7_dias": ">= 0", "media_14_dias": ">= 0",
                                "nota": "si no se envian, el backend las calcula desde detalle_ventas"},
  "salida": {"prediccion_id": "id en la tabla predicciones", "fecha": "YYYY-MM-DD", "producto_id": "entero", "producto": "texto",
             "unidades_predichas": "decimal", "unidades_sugeridas": "entero (umbral por costo)", "intervalo_80": "[inferior, superior]",
             "probabilidad_cubrir_demanda": "0-1", "fuente": "modelo | respaldo_media_movil", "alerta": "texto o null",
             "mensaje": "explicacion en lenguaje de negocio", "modelo_version": art_json["version"], "fecha_hora": "ISO 8601"},
}
json.dump(esquema, open("model/esquema_prediccion.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# Registro NUEVO: el dia siguiente al corte (dia de la prueba del sistema), producto 3, variables desde el historial
F_NUEVA = str((pd.Timestamp(FECHA_CORTE) + pd.Timedelta(days=1)).date())
s3 = panel_full[3]
x0 = {"lag_1": float(s3.iloc[-1]), "lag_7": float(s3.iloc[-7]), "media_7": float(s3.iloc[-7:].mean()), "media_14": float(s3.iloc[-14:].mean()),
      "fin_de_semana": int(pd.Timestamp(F_NUEVA).dayofweek in (5, 6)), "fecha_especial": int(pd.Timestamp(F_NUEVA) in ESPECIALES),
      "dia_semana": str(pd.Timestamp(F_NUEVA).dayofweek), "producto_id": "3"}
y0 = max(0.0, predecir_json(art_json, x0)); q0 = int(np.ceil(max(y0 + MARGEN["3"], 0)))
print("ENTRADA:", {"fecha": F_NUEVA, "producto_id": 3, "unidades_ayer": x0["lag_1"], "unidades_hace_7_dias": x0["lag_7"],
                   "media_7_dias": round(x0["media_7"], 3), "media_14_dias": round(x0["media_14"], 3)})
print("SALIDA :", {"unidades_predichas": round(float(y0), 2), "unidades_sugeridas": q0, "modelo_version": art_json["version"]})
d_full.to_csv("data/dataset_modelado_final.csv", index=False)
d.to_csv("data/dataset_modelado_proy.csv", index=False)
""")

md(r"""
## 12. Conclusión del ciclo de mejora
* **Corrección (2a)**: la CV mal ordenada de APF3 elegía α = 100; corregida elige otro α y el modelo de APF3 corregido mejora su MAE de prueba. La lista de productos no cambia al elegirla solo con entrenamiento.
* **Mejora (2b)**: (a) variables de negocio y (c) cambio de algoritmo **no** mejoran la validación → se conserva el modelo corregido (decisión argumentada: más complejidad sin ganancia). La línea (d) sí mejora la **métrica de negocio**: la cantidad sugerida por costo reduce el costo diario de faltantes y sobrantes en soles frente a redondear la predicción (APF3) y frente a la regla actual del MVP.
* **Límite**: datos 100 % simulados; la señal producto-día es débil. Las cifras en soles son estimaciones a precio y costo de catálogo, no ahorros medidos.
""")

nb = nbf.v4.new_notebook(); nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, "PROY_TD_Grupo9_ML.ipynb")
print("notebook generado con", len(C), "celdas")
