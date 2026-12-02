"""
PROY - Genera el historial SIMULADO del 12/10/2026 hasta la fecha de corte (por defecto 04/12/2026)
y lo escribe como INSERTs dentro de polleria_db.sql (sección HISTORIAL SIMULADO).

No son copias de días: cada día nuevo se arma por remuestreo con semilla fija (reproducible):
  1. N.º de tickets ~ Poisson(promedio de tickets de ese día de la semana en el semestre base).
  2. Cada ticket se toma de un ticket real del semestre base del MISMO día de la semana (fechas
     especiales excluidas): conserva una canasta de productos, tipo de venta, medio de pago y
     observación que sí ocurrieron juntos. La hora se desplaza al azar ±25 min.
  3. Pedidos (delivery) con los datos del pedido del ticket de origen y su misma demora de entrega.
  4. Una caja por día: saldo inicial, egresos y diferencia de arqueo tomados de la distribución del
     semestre; total_ventas y total_efectivo se recalculan con los tickets del día (misma regla de la base).
La numeración continúa la de la base (B-, F-, T-, PED-). Las ventas quedan con origen = 'simulado'
(por el UPDATE de polleria_db.sql), sin textos visibles que las distingan en la interfaz.

Uso:  python 02_generar_historial.py ../polleria_db.sql 2026-12-04
"""
import re
import sqlite3
import sys

import numpy as np
import pandas as pd

SQL = sys.argv[1] if len(sys.argv) > 1 else "../polleria_db.sql"
HASTA = pd.Timestamp(sys.argv[2] if len(sys.argv) > 2 else "2026-12-04")
SEED = 42
INICIO_BLOQUE = "-- ----------------------------------------------------------------------------\n-- HISTORIAL SIMULADO"
FIN_BLOQUE = "-- ----------------------------------------------------------------------------\n-- PROY: rótulo de origen."
ESPECIALES = pd.to_datetime(["2026-05-10", "2026-06-21", "2026-07-19", "2026-07-28", "2026-07-29"])
TZ = pd.Timedelta(hours=5)                                # UTC = hora de Lima + 5 h
rng = np.random.default_rng(SEED)

texto = open(SQL, encoding="utf8").read()
if INICIO_BLOQUE in texto:                                # se reemplaza el bloque anterior, si existe
    texto = texto[:texto.index(INICIO_BLOQUE)] + texto[texto.index(FIN_BLOQUE):]

# ---------- lectura de la base del semestre (solo las tablas necesarias) ----------
db = sqlite3.connect(":memory:"); creadas = set(); COLS = {}
patron = r"INSERT INTO `(ventas|detalle_ventas|caja|caja_egresos|pedidos)` \(([^)]*)\) VALUES\n(.*?);\n"
for tabla, cols, cuerpo in re.findall(patron, texto, re.S):
    cols = cols.replace("`", ""); COLS[tabla] = [c.strip() for c in cols.split(",")]
    if tabla not in creadas:
        db.execute(f"CREATE TABLE {tabla} ({cols})"); creadas.add(tabla)
    db.execute(f"INSERT INTO {tabla} ({cols}) VALUES {cuerpo.replace(chr(92) + chr(39), chr(39) * 2)}")
q = lambda s: pd.read_sql(s, db)
V, D, C, E, P = q("select * from ventas"), q("select * from detalle_ventas"), q("select * from caja"), q("select * from caja_egresos"), q("select * from pedidos")
for df, cols in [(V, ["created_at", "updated_at"]), (C, ["fecha_apertura", "fecha_cierre"]), (E, ["created_at"]),
                 (P, ["created_at", "updated_at", "fecha_entrega"])]:
    for c in cols: df[c] = pd.to_datetime(df[c])
for c in ["subtotal", "igv", "descuento", "total", "monto_recibido", "vuelto"]: V[c] = pd.to_numeric(V[c])
for c in ["saldo_inicial", "diferencia"]: C[c] = pd.to_numeric(C[c])
E["monto"] = pd.to_numeric(E["monto"])

V["local"] = V.created_at - TZ; V["dia"] = V.local.dt.normalize()
base = V[(V.dia >= "2026-04-12") & (V.dia <= "2026-10-11") & (~V.dia.isin(ESPECIALES))]
tickets_por_dia = base.groupby("dia").size()
media_tickets = tickets_por_dia.groupby(tickets_por_dia.index.dayofweek).mean()
C["dia"] = (C.fecha_apertura - TZ).dt.normalize()
egresos_por_caja = {k: g for k, g in E.groupby("caja_id")}

# Regla de la base para la caja (se verifica antes de usarla)
ok = []
for _, c in C.iterrows():
    vc = V[(V.caja_id == c.id) & (V.estado == "completada")]
    ok.append(abs(vc.total.sum() - float(c.total_ventas)) < 0.01 and abs(vc[vc.metodo_pago == "efectivo"].total.sum() - float(c.total_efectivo)) < 0.01)
print(f"Regla de caja verificada en {np.mean(ok):.0%} de las cajas base (total_ventas y total_efectivo = suma de sus ventas)")

# ---------- generación ----------
sig = {"venta": int(V.id.max()) + 1, "caja": int(C.id.max()) + 1, "egreso": int(E.id.max()) + 1, "pedido": int(P.id.max()) + 1}
num = {p: int(V[V.numero_comprobante.str.startswith(p)].numero_comprobante.str[2:].astype(int).max()) for p in ["B-", "F-", "T-"]}
num_ped = int(P.numero_pedido.str[4:].astype(int).max())
out = {k: [] for k in ["caja", "caja_egresos", "ventas", "detalle_ventas", "pedidos"]}
fmt = lambda t: None if pd.isna(t) else t.strftime("%Y-%m-%d %H:%M:%S")
pref = {"boleta": "B-", "factura": "F-", "ticket": "T-"}

dia = pd.Timestamp("2026-10-12")
while dia <= HASTA:
    dow = dia.dayofweek
    pool = base[base.dia.dt.dayofweek == dow]
    n = max(5, int(rng.poisson(media_tickets[dow])))
    elegidos = pool.iloc[rng.choice(len(pool), size=n, replace=True)].copy()
    horas = (elegidos.local - elegidos.dia) + pd.to_timedelta(rng.integers(-25 * 60, 25 * 60, size=n), unit="s")
    horas = horas.clip(pd.Timedelta(hours=11, minutes=55), pd.Timedelta(hours=23, minutes=50))
    elegidos["nueva_local"] = dia + horas.values
    elegidos = elegidos.sort_values("nueva_local")

    # caja del día
    c_mod = C[C.dia.dt.dayofweek == dow].iloc[int(rng.integers(0, (C.dia.dt.dayofweek == dow).sum()))]
    caja_id = sig["caja"]; sig["caja"] += 1
    apertura = dia + pd.Timedelta(hours=11, minutes=35) + pd.Timedelta(seconds=int(rng.integers(0, 20 * 60)))
    cierre = dia + pd.Timedelta(hours=23, minutes=55) + pd.Timedelta(seconds=int(rng.integers(0, 20 * 60)))
    gastos = 0.0
    for _, e in egresos_por_caja.get(c_mod.id, pd.DataFrame()).iterrows():
        h = dia + pd.Timedelta(hours=int(rng.integers(13, 22)), minutes=int(rng.integers(0, 60)), seconds=int(rng.integers(0, 60)))
        out["caja_egresos"].append([sig["egreso"], caja_id, e.concepto, f"{e.monto:.2f}", int(e.usuario_id) if pd.notna(e.usuario_id) else None, fmt(h + TZ)])
        sig["egreso"] += 1; gastos += float(e.monto)

    tot_ventas = tot_efectivo = 0.0
    for _, t in elegidos.iterrows():
        vid = sig["venta"]; sig["venta"] += 1
        p = pref[t.tipo_comprobante]; num[p] += 1
        estado = "completada" if t.estado == "pendiente" else t.estado
        creado = t.nueva_local + TZ
        out["ventas"].append([vid, f"{p}{num[p]:06d}", t.tipo_comprobante, t.tipo_venta, None if pd.isna(t.cliente_id) else int(t.cliente_id),
                              int(t.usuario_id), caja_id, f"{t.subtotal:.2f}", f"{t.igv:.2f}", f"{t.descuento:.2f}", f"{t.total:.2f}", t.metodo_pago,
                              f"{t.monto_recibido:.2f}", f"{t.vuelto:.2f}", estado, None if pd.isna(t.observaciones) else t.observaciones, fmt(creado), fmt(creado)])
        if estado == "completada":
            tot_ventas += t.total
            if t.metodo_pago == "efectivo": tot_efectivo += t.total
        for _, d in D[D.venta_id == t.id].iterrows():
            out["detalle_ventas"].append([None, vid, int(d.producto_id), d.cantidad, d.precio_unitario, d.descuento, d.subtotal])
        ped = P[P.venta_id == t.id]
        if len(ped):
            pe = ped.iloc[0]; num_ped += 1
            out["pedidos"].append([sig["pedido"], f"PED-{num_ped:06d}", pe.canal, None if pd.isna(pe.cliente_id) else int(pe.cliente_id),
                                   pe.contacto_nombre, pe.contacto_telefono, int(pe.usuario_id), None if pd.isna(pe.repartidor_id) else int(pe.repartidor_id),
                                   vid, pe.direccion_entrega, None if pd.isna(pe.referencia) else pe.referencia, pe.costo_delivery, pe.estado,
                                   None if pd.isna(pe.notas) else pe.notas, int(pe.tiempo_estimado),
                                   fmt(creado - TZ + (pe.fecha_entrega - (pe.created_at - TZ))), fmt(creado), fmt(creado + (pe.updated_at - pe.created_at))])
            sig["pedido"] += 1

    dif = float(c_mod.diferencia)
    saldo_ini = float(c_mod.saldo_inicial); saldo_fin = saldo_ini + tot_efectivo - gastos
    obs = (None if rng.random() < 0.75 else "Cierre sin novedades") if abs(dif) < 0.005 else \
          (f"Faltante de S/ {abs(dif):.2f} en el arqueo" if dif < 0 else f"Sobrante de S/ {dif:.2f} en el arqueo")
    out["caja"].append([caja_id, int(c_mod.usuario_id), f"{saldo_ini:.2f}", f"{saldo_fin:.2f}", f"{tot_ventas:.2f}", f"{gastos:.2f}",
                        f"{tot_efectivo:.2f}", f"{saldo_fin + dif:.2f}", f"{dif:.2f}", "cerrada", obs, fmt(apertura + TZ), fmt(cierre + TZ)])
    dia += pd.Timedelta(days=1)

# ---------- escritura en el mismo formato de la base ----------
def lit(v):
    if v is None or (isinstance(v, float) and np.isnan(v)): return "NULL"
    if isinstance(v, (int, np.integer)): return str(int(v))
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"
def insert(tabla, cols, filas):
    if not filas: return ""
    cab = f"INSERT INTO `{tabla}` (" + ",".join(f"`{c}`" for c in cols) + ") VALUES\n"
    return cab + ",\n".join("(" + ",".join(lit(v) for v in f) + ")" for f in filas) + ";\n\n"
cols_det = [c for c in COLS["detalle_ventas"]]
filas_det = out["detalle_ventas"]
if cols_det[0] == "id":                                    # id continuo para el detalle
    ini = int(D.id.max()) + 1
    for k, f in enumerate(filas_det): f[0] = ini + k
else:
    filas_det = [f[1:] for f in filas_det]
bloque = (INICIO_BLOQUE + f" DEL 12-10-2026 AL {HASTA:%d-%m-%Y}\n"
          "-- Generado con PROY/02_generar_historial.py (semilla 42, reproducible). Cada día se arma por remuestreo\n"
          "-- de tickets reales del semestre base del mismo día de la semana; no son copias de días completos.\n"
          f"--   caja: {len(out['caja'])} · caja_egresos: {len(out['caja_egresos'])} · ventas: {len(out['ventas'])} · "
          f"detalle_ventas: {len(filas_det)} · pedidos: {len(out['pedidos'])}\n"
          "-- ----------------------------------------------------------------------------\n\n"
          + insert("caja", COLS["caja"], out["caja"]) + insert("caja_egresos", COLS["caja_egresos"], out["caja_egresos"])
          + insert("ventas", COLS["ventas"], out["ventas"]) + insert("detalle_ventas", cols_det, filas_det)
          + insert("pedidos", COLS["pedidos"], out["pedidos"]))
texto = texto.replace(FIN_BLOQUE, bloque + FIN_BLOQUE, 1)
open(SQL, "w", encoding="utf8", newline="\n").write(texto)
print({k: len(v) for k, v in out.items()}, "| hasta", HASTA.date())
