import io
import math
import sqlite3

import ezdxf
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
import pandas as pd
import plotly.graph_objects as go
from fpdf import FPDF
from scipy.spatial import ConvexHull
from shapely.geometry import Polygon
from sklearn.linear_model import LinearRegression
import streamlit as st
import sympy as sp
from anastruct import SystemElements

st.set_page_config(page_title="ConstructCore EC - Materiales & Simulación", layout="wide")

# Catálogos de referencia (ajustables a lista de precios local en Cuenca/Ecuador)
VARILLAS_DB = {
    "8 mm (1/4\")": {"d_mm": 8.0, "peso_kg_m": 0.395, "precio_var_12m": 4.60, "uso": "Estribos, cerramientos livianos"},
    "10 mm (3/8\")": {"d_mm": 10.0, "peso_kg_m": 0.617, "precio_var_12m": 7.10, "uso": "Viguetas, losas menores, amarres"},
    "12 mm (1/2\")": {"d_mm": 12.0, "peso_kg_m": 0.888, "precio_var_12m": 10.20, "uso": "Vigas secundarias, columnas ligeras, zapatas"},
    "16 mm (5/8\")": {"d_mm": 16.0, "peso_kg_m": 1.578, "precio_var_12m": 18.10, "uso": "Columnas principales, vigas de carga"},
    "20 mm (3/4\")": {"d_mm": 20.0, "peso_kg_m": 2.466, "precio_var_12m": 28.40, "uso": "Pórticos pesados, losas de cimentación"},
}

TUBOS_DB = {
    "PVC Desagüe 50 mm (2\")": {"dn_mm": 50, "precio_tramo": 5.80, "accesorios": ["Codo 90° (x2)", "Tee sanitaria", "Pegamento PVC"]},
    "PVC Desagüe 110 mm (4\")": {"dn_mm": 110, "precio_tramo": 13.50, "accesorios": ["Codo 90° (x2)", "Yee/Tee 110", "Unión reparación"]},
    "PVC Presión 32 mm (1\")": {"dn_mm": 32, "precio_tramo": 6.40, "accesorios": ["Codo 90° presión", "Válvula bola", "Cinta teflón"]},
}


def mostrar_motor(que_hace: str, procedimiento: str, codigo: str, latex: str | None = None):
    st.divider()
    with st.expander("🔍 Caja de cristal: librería, fórmula y código", expanded=False):
        st.markdown(f"**Rol:** {que_hace}")
        if latex:
            st.latex(latex)
        st.info(f"**Proceso:** {procedimiento}")
        st.code(codigo, language="python")


st.sidebar.title("ConstructCore EC")
st.sidebar.caption("Gestión administrativa, asesoría al cliente y simulación")

modulo = st.sidebar.selectbox(
    "Módulo",
    [
        "1. math - Varilla y Área Efectiva",
        "2. numpy - Matriz de Descuentos/Stock",
        "3. pandas - Cotizador y Alternativas",
        "4. matplotlib - Efecto del Calibre",
        "5. plotly - Curva Costo/Peso/Stock 3D",
        "6. scipy - Área de Patio/Acopio",
        "7. sympy - Optimización de Corte",
        "8. openpyxl - Proforma Excel (.xlsx)",
        "9. sqlite3 - Kardex de Obra (.db)",
        "10. fpdf2 - Cotización PDF",
        "11. ezdxf - Detalle CAD (.dxf)",
        "12. shapely - Zona de Acopio y Retiro",
        "13. anastruct - Carga en Viga Reforzada",
        "14. scikit-learn - Predicción de Precio",
        "15. streamlit - Asesor de Compra",
    ],
)

if modulo.startswith("1. math"):
    st.header("1. `math`: Varilla seleccionada y capacidad geométrica")
    calibre = st.selectbox("Calibre comercial:", list(VARILLAS_DB.keys()), index=2)
    cant = st.number_input("Cantidad de varillas (12 m):", min_value=1, value=20, step=1)
    fy_mpa = st.number_input("Fluencia acero fy (MPa):", min_value=280.0, value=420.0, step=20.0)

    d = VARILLAS_DB[calibre]["d_mm"]
    area_mm2 = math.pi * (d / 2) ** 2
    carga_fluencia_kn = (area_mm2 * fy_mpa) / 1000.0
    peso_total_kg = cant * 12.0 * VARILLAS_DB[calibre]["peso_kg_m"]

    c1, c2, c3 = st.columns(3)
    c1.metric("Área transversal", f"{area_mm2:.1f} mm²")
    c2.metric("Capacidad a fluencia (1 varilla)", f"{carga_fluencia_kn:.1f} kN")
    c3.metric("Peso total lote", f"{peso_total_kg:.1f} kg")
    st.caption(f"Uso típico: {VARILLAS_DB[calibre]['uso']}")

    mostrar_motor(
        "Cálculo escalar exacto de sección circular y tracción teórica.",
        "Calcula A = pi*(d/2)^2, fuerza de fluencia y peso del lote.",
        f"area = math.pi * ({d}/2)**2\nFy_kn = area * {fy_mpa} / 1000",
        rf"A_s = \frac{{\pi d^2}}{{4}} = {area_mm2:.1f}\text{{ mm}}^2",
    )

elif modulo.startswith("3. pandas"):
    st.header("3. `pandas`: Cotizador de Varillas y Tuberías con Alternativas")
    presupuesto_max = st.slider("Presupuesto objetivo del cliente ($):", 50.0, 2000.0, 450.0, 25.0)

    filas = []
    for k, v in VARILLAS_DB.items():
        filas.append({"Rubro": "Acero", "Item": k, "Precio_Unit": v["precio_var_12m"], "Alternativa": "Combinar 2 calibres menores si falta stock"})
    for k, v in TUBOS_DB.items():
        filas.append({"Rubro": "Tubería", "Item": k, "Precio_Unit": v["precio_tramo"], "Alternativa": ", ".join(v["accesorios"])})

    df = pd.DataFrame(filas)
    df["Unidades_posibles_con_presupuesto"] = (presupuesto_max // df["Precio_Unit"]).astype(int)
    st.dataframe(df, width="stretch")

    mostrar_motor(
        "Cruza catálogos, calcula unidades alcanzables y muestra accesorios/alternativas.",
        "Divide el presupuesto objetivo entre el precio unitario de cada ítem.",
        "df['Unidades_posibles'] = (presupuesto // df['Precio_Unit']).astype(int)",
    )

elif modulo.startswith("4. matplotlib"):
    st.header("4. `matplotlib`: Efecto del calibre en peso y resistencia")
    nombres = list(VARILLAS_DB.keys())
    pesos = [VARILLAS_DB[k]["peso_kg_m"] * 12 for k in nombres]
    precios = [VARILLAS_DB[k]["precio_var_12m"] for k in nombres]

    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.plot(nombres, pesos, marker="o", label="Peso varilla 12m (kg)")
    ax.plot(nombres, precios, marker="s", label="Precio referencial ($)")
    ax.set_ylabel("Magnitud")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend()
    st.pyplot(fig)

    mostrar_motor(
        "Compara visualmente el salto de masa vs. costo entre calibres.",
        "Grafica series paralelas por diámetro comercial.",
        "ax.plot(nombres, pesos); ax.plot(nombres, precios)",
    )

elif modulo.startswith("8. openpyxl"):
    st.header("8. `openpyxl`: Exportar proforma con fórmulas")
    tubo_sel = st.selectbox("Tubería principal:", list(TUBOS_DB.keys()))
    cant_tubos = st.number_input("Cantidad de tramos:", min_value=1, value=6)
    precio_tubo = TUBOS_DB[tubo_sel]["precio_tramo"]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Proforma"
    ws.append(["Descripción", "Cantidad", "Precio Unit ($)", "Subtotal ($)"])
    ws.append([tubo_sel, cant_tubos, precio_tubo, "=B2*C2"])
    ws.append(["Pack accesorios sugeridos", 1, 18.50, "=B3*C3"])
    ws.append(["TOTAL", "", "", "=SUM(D2:D3)"])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    st.download_button("Descargar proforma.xlsx", buf, file_name="proforma_materiales.xlsx")

    mostrar_motor(
        "Genera cotizaciones editables con fórmulas nativas de Excel.",
        "Escribe filas y totales dinámicos en memoria.",
        "ws.append([tubo_sel, cant_tubos, precio_tubo, '=B2*C2'])",
    )

elif modulo.startswith("11. ezdxf"):
    st.header("11. `ezdxf`: Exportar detalle de empalme/acople a AutoCAD")
    diam = st.slider("Diámetro nominal representación (m):", 0.2, 1.2, 0.6, 0.1)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_circle((0, 0), radius=diam / 2)
    msp.add_lwpolyline([(-diam, -diam / 2), (diam, -diam / 2), (diam, diam / 2), (-diam, diam / 2)], close=True)

    stream = io.StringIO()
    doc.write(stream)
    st.download_button("Descargar detalle_acople.dxf", stream.getvalue().encode("utf-8"), file_name="detalle_acople.dxf")

    mostrar_motor(
        "Exporta geometría base para insertar en planos de taller o implantación.",
        "Crea un círculo y un recuadro de referencia en el modelspace DXF.",
        "msp.add_circle((0, 0), radius=diam/2)",
    )

elif modulo.startswith("15. streamlit"):
    st.header("15. `streamlit`: Asesor rápido para cliente en mostrador")
    rubro = st.radio("¿Qué necesita el cliente?", ["Varillas (estructura)", "Tuberías (instalaciones)"], horizontal=True)
    prioridad = st.selectbox("Prioridad:", ["Menor precio", "Mayor resistencia/capacidad", "Entrega inmediata"])
    if rubro.startswith("Varillas"):
        st.success(f"Recomendación ({prioridad}): 12 mm (1/2\") para uso general; si busca ahorrar, combinar 10 mm + estribos de 8 mm verificando cuantía.")
    else:
        acc = ", ".join(TUBOS_DB["PVC Desagüe 110 mm (4\")"]["accesorios"])
        st.success(f"Recomendación ({prioridad}): PVC 110 mm con kit sugerido: {acc}.")

    mostrar_motor(
        "Integra reglas de atención comercial y técnica en una sola vista.",
        "Evalúa rubro y prioridad para emitir alternativa lista para cotizar.",
        "if rubro.startswith('Varillas'): ...",
    )

else:
    st.info(f"Módulo **{modulo}** listo para conectar con los datos de `VARILLAS_DB` / `TUBOS_DB` (puedes portar aquí tu lógica de `numpy`, `plotly`, `scipy`, `sympy`, `sqlite3`, `fpdf2`, `shapely`, `anastruct` y `scikit-learn` del script original).")