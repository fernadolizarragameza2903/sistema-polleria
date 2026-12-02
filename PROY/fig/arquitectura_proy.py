import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
fig, ax = plt.subplots(figsize=(10, 8.6), dpi=200); ax.set_xlim(0, 100); ax.set_ylim(0, 86); ax.axis("off")
AZ, BD, NA, VE = "#E8F0FA", "#1F3A5F", "#FDF1E4", "#E9F6EC"
def caja(x, y, w, h, txt, fc=AZ, ec=BD, ls="-", fs=9.5, bold_first=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4", fc=fc, ec=ec, lw=1.3, ls=ls))
    l = txt.split("\n")
    ax.text(x + w/2, y + h - 2.2, l[0], ha="center", va="top", fontsize=fs+0.5, weight="bold" if bold_first else "normal", color="#111")
    ax.text(x + w/2, y + h - 5.4, "\n".join(l[1:]), ha="center", va="top", fontsize=fs-0.7, color="#222", linespacing=1.35)
def flecha(x1, y1, x2, y2, txt="", ls="-", off=(1, 0)):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=1.2, color="#333", ls=ls))
    if txt: ax.text((x1+x2)/2 + off[0], (y1+y2)/2 + off[1], txt, fontsize=8, color="#333", ha="left", va="center",
                    bbox=dict(fc="white", ec="none", pad=1))
caja(30, 76, 40, 8.5, "Usuarios: propietaria, cajero\ncelular o PC con navegador (HTTPS)")
# Render
ax.add_patch(FancyBboxPatch((2, 26), 70, 44, boxstyle="round,pad=0.5", fc="#FFFDE8", ec="#B5A642", lw=1.1))
ax.text(4, 68.3, "Render (plan gratuito) · 2 servicios", fontsize=9, color="#6B6200", weight="bold")
caja(8, 55, 58, 10, "Static Site · polleria-web\nReact 18 + Vite · POS · Caja · Dashboard · Reportes\nDemanda (IA): compra sugerida, prueba, registro")
caja(8, 29, 58, 21, "Web Service · polleria-api (Node + Express + Sequelize)\nJWT · bcrypt · roles · auditoría · validación de entradas\n\nPunto de inferencia ML: /api/ml (mlService + mlNucleo)\nmodelo_demanda.json · versión PROY-2026-12-04-f80942ff\numbral por costo · límite de tiempo · regla de respaldo",
     fc=VE, ec="#2E7D32")
caja(2, 3, 38, 16, "MySQL 8 en Aiven (plan gratuito)\nventas (origen) · detalle_ventas · productos\ncaja · clientes (consentimiento) · audit_log\npredicciones · vw_dataset_demanda_diaria")
caja(48, 3, 50, 16, "Entrenamiento fuera de línea (Python)\nPROY_TD_Grupo9_ML.ipynb · scikit-learn\nPipeline Ridge + exportación JSON/joblib\n(paridad < 1e-9 · npm test)", fc=NA, ec="#C0631A", ls="--")
caja(76, 55, 22, 10, "WhatsApp\nenlace wa.me con\nel resumen del día")
flecha(50, 76, 50, 65.4, "HTTPS")
flecha(37, 55, 37, 50.4, "HTTP/JSON · token JWT")
flecha(20, 29, 20, 19.4, "SQL / TLS")
flecha(73, 19.4, 60, 28.6, "copia modelo_demanda.json al repo", ls="--", off=(-3, 2))
flecha(66, 60, 75.6, 60)
plt.savefig("arquitectura_proy.png", bbox_inches="tight", facecolor="white"); print("ok")
