"""
PROY - Paukeñito Pollos & Parrillas
Construye el dataset final a partir del respaldo de la base del MVP (polleria_db.sql),
replicando la vista vw_dataset_demanda_diaria (Contrato de Datos de APF2).

Uso:  python 01_construir_dataset.py ../polleria_db.sql data [AAAA-MM-DD]

Con la fecha opcional (p. ej. 2026-12-04) se genera ademas data/dataset_demanda_diaria_final.csv:
el periodo del contrato MAS el historial simulado que trae polleria_db.sql hasta esa fecha
(seccion HISTORIAL SIMULADO, generada con 02_generar_historial.py). Es exactamente lo que muestra la
vista vw_dataset_demanda_diaria de la base despues de importar el archivo.

"""
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

SQL_PATH = sys.argv[1] if len(sys.argv) > 1 else "../polleria_db.sql"
OUT_DIR = Path(sys.argv[2] if len(sys.argv) > 2 else "data")
OUT_DIR.mkdir(exist_ok=True)
HASTA = sys.argv[3] if len(sys.argv) > 3 else None

sql = open(SQL_PATH, encoding="utf8").read()
db = sqlite3.connect(":memory:")
creadas = set()
patron = r"INSERT INTO `(ventas|detalle_ventas|productos|categorias)` \(([^)]*)\) VALUES\n(.*?);\n"
for tabla, cols, cuerpo in re.findall(patron, sql, re.S):
    cols = cols.replace("`", "")
    if tabla not in creadas:
        db.execute(f"CREATE TABLE {tabla} ({cols})")
        creadas.add(tabla)
    cuerpo = cuerpo.replace("\\'", "''")
    db.execute(f"INSERT INTO {tabla} ({cols}) VALUES {cuerpo}")

cols_v = [r[1] for r in db.execute("PRAGMA table_info(ventas)")]
sel_origen = "origen" if "origen" in cols_v else "'simulado' AS origen"
ventas = pd.read_sql(f"SELECT id, tipo_venta, estado, created_at, {sel_origen} FROM ventas", db)
det = pd.read_sql("SELECT venta_id, producto_id, cantidad, subtotal FROM detalle_ventas", db)
prod = pd.read_sql(
    "SELECT p.id AS producto_id, p.nombre AS producto, c.nombre AS categoria, p.precio, p.precio_costo "
    "FROM productos p LEFT JOIN categorias c ON c.id = p.categoria_id", db)
det["cantidad"] = pd.to_numeric(det["cantidad"])
det["subtotal"] = pd.to_numeric(det["subtotal"])
prod["precio"] = pd.to_numeric(prod["precio"])
prod["precio_costo"] = pd.to_numeric(prod["precio_costo"])

ventas["created_at"] = pd.to_datetime(ventas["created_at"]) - pd.Timedelta(hours=5)
ventas["fecha"] = ventas["created_at"].dt.normalize()
ok = ventas[
    (ventas["estado"] == "completada")
    & (ventas["origen"] != "prueba")
    & (ventas["fecha"] >= "2026-04-12")
    & (ventas["fecha"] <= "2026-10-11")
]

def agregar(ventas_ok):
    x = det.merge(ventas_ok[["id", "fecha", "tipo_venta", "origen"]], left_on="venta_id", right_on="id").merge(
        prod[["producto_id", "producto", "categoria"]], on="producto_id")
    o = (x.groupby(["fecha", "producto_id", "producto", "categoria", "tipo_venta", "origen"], as_index=False)
         .agg(unidades_vendidas=("cantidad", "sum"), monto_vendido=("subtotal", "sum")))
    o["dia_semana"] = (o["fecha"].dt.dayofweek + 1) % 7 + 1      # 1 = domingo ... 7 = sabado (contrato)
    o["fecha"] = o["fecha"].dt.strftime("%Y-%m-%d")
    return o[["fecha", "dia_semana", "producto_id", "producto", "categoria", "tipo_venta",
              "unidades_vendidas", "monto_vendido", "origen"]].sort_values(["fecha", "producto_id", "tipo_venta"])

out = agregar(ok)
out.to_csv(OUT_DIR / "dataset_demanda_diaria.csv", index=False, encoding="utf-8")
prod.sort_values("producto_id").to_csv(OUT_DIR / "productos_costos.csv", index=False, encoding="utf-8")

print("ventas completadas en periodo:", ok.shape[0])
print("filas de la vista:", out.shape[0], "| productos:", out["producto_id"].nunique())
print("origen:", out["origen"].value_counts().to_dict())
print("rango:", out["fecha"].min(), "->", out["fecha"].max())

if HASTA:
    fin = ventas[(ventas["estado"] == "completada") & (ventas["origen"] != "prueba")
                 & (ventas["fecha"] >= "2026-04-12") & (ventas["fecha"] <= HASTA)]
    final = agregar(fin)
    final.to_csv(OUT_DIR / "dataset_demanda_diaria_final.csv", index=False, encoding="utf-8")
    print(f"dataset final hasta {HASTA}: {len(final):,} filas | {final['fecha'].nunique()} dias | {len(fin):,} ventas completadas")
