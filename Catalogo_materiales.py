import io, math, sqlite3, ezdxf, openpyxl, pandas as pd, numpy as np, matplotlib.pyplot as plt, plotly.graph_objects as go, streamlit as st, sympy as sp
from fpdf import FPDF
from scipy.spatial import ConvexHull
from shapely.geometry import Polygon
from sklearn.linear_model import LinearRegression
try:
    from anastruct import SystemElements
    ANASTRUCT_OK = True
except ImportError:
    SystemElements, ANASTRUCT_OK = None, False

st.set_page_config(page_title="ConstructCore EC - Materiales y Cálculo Técnico", layout="wide")
st.markdown("""<style>
[data-testid="stSidebar"]{background:#0b0d10;color:#f5f5f5;}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3,[data-testid="stSidebar"] label,[data-testid="stSidebar"] p,[data-testid="stSidebar"] .stCaption,[data-testid="stSidebar"] small{color:#f5f5f5!important;opacity:1!important;}
[data-testid="stSidebar"] [data-baseweb="select"]>div{background:#fff!important;border:2px solid #d90429!important;border-radius:8px!important;}
[data-testid="stSidebar"] [data-baseweb="select"] *,[data-testid="stSidebar"] [data-baseweb="select"] svg{color:#111!important;fill:#111!important;opacity:1!important;}
[data-testid="stSidebar"] [data-baseweb="popover"] ul,[data-testid="stSidebar"] [data-baseweb="popover"] li,[role="listbox"] li{background:#fff!important;color:#111!important;}
[data-testid="stSidebar"] [data-baseweb="popover"] li[aria-selected="true"],[role="listbox"] li[aria-selected="true"]{background:#ffccd5!important;color:#0b0d10!important;font-weight:700!important;border-left:4px solid #d90429!important;}
.cato-badge{background:#d90429;color:#fff!important;font-weight:800;font-size:1.25rem;text-align:center;padding:10px 12px;border-radius:8px;border:2px solid #ff4d6d;margin-bottom:12px;}
.modulo-activo-pill{margin-top:10px;padding:8px 10px;border-radius:8px;background:#ffe5ea;border-left:4px solid #d90429;color:#111!important;font-size:.88rem;font-weight:700;}
</style>""", unsafe_allow_html=True)

VARILLAS_DB = {
    '8 mm (1/4")': {"d_mm": 8.0, "peso_kg_m": 0.395, "precio_var_12m": 4.60, "uso": "Estribos"},
    '10 mm (3/8")': {"d_mm": 10.0, "peso_kg_m": 0.617, "precio_var_12m": 7.10, "uso": "Viguetas"},
    '12 mm (1/2")': {"d_mm": 12.0, "peso_kg_m": 0.888, "precio_var_12m": 10.20, "uso": "Vigas secundarias"},
    '16 mm (5/8")': {"d_mm": 16.0, "peso_kg_m": 1.578, "precio_var_12m": 18.10, "uso": "Columnas principales"},
    '20 mm (3/4")': {"d_mm": 20.0, "peso_kg_m": 2.466, "precio_var_12m": 28.40, "uso": "Pórticos pesados"},
}
TUBOS_DB = {
    'PVC Desagüe 50 mm (2")': {"dn_mm": 50, "precio_tramo": 5.80, "accesorios": ["Codo 90°", "Tee"]},
    'PVC Desagüe 110 mm (4")': {"dn_mm": 110, "precio_tramo": 13.50, "accesorios": ["Codo 90°", "Yee 110"]},
    'PVC Presión 32 mm (1")': {"dn_mm": 32, "precio_tramo": 6.40, "accesorios": ["Válvula", "Teflón"]},
}

def mostrar_motor(rol, proc, code):
    with st.expander("Caja de cristal", expanded=False):
        st.write(rol); st.info(proc); st.code(code, language="python")

st.sidebar.markdown('<div class="cato-badge">CATO S.C</div>', unsafe_allow_html=True)
st.sidebar.title("ConstructCore EC")
st.sidebar.caption("Gestión administrativa, asesoría al cliente y cálculo técnico")
mods = [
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
]
modulo = st.sidebar.selectbox("Módulo", mods)
st.sidebar.markdown(f'<div class="modulo-activo-pill">Activo: {modulo}</div>', unsafe_allow_html=True)

if modulo.startswith("1. math"):
    c = st.selectbox("Calibre", list(VARILLAS_DB)); n = st.number_input("Varillas", 1, 500, 20)
    d = VARILLAS_DB[c]["d_mm"]; st.metric("Área (mm²)", f"{math.pi*(d/2)**2:.1f}"); st.metric("Peso (kg)", f"{n*12*VARILLAS_DB[c]['peso_kg_m']:.1f}")
elif modulo.startswith("2. numpy"):
    p = np.array([v["precio_var_12m"] for v in VARILLAS_DB.values()])
    q = np.array([st.number_input(k, 0, 500, 10, key=k) for k in VARILLAS_DB])
    desc = st.slider("Desc %", 0, 25, 10); st.metric("Total", f"${(p*q).sum()*(1-desc/100):,.2f}")
elif modulo.startswith("3. pandas"):
    pres = st.slider("Presupuesto $", 50, 2000, 450)
    df = pd.DataFrame([{"Item": k, "Precio": v["precio_var_12m"]} for k, v in VARILLAS_DB.items()])
    df["Unidades"] = (pres // df["Precio"]).astype(int); st.dataframe(df, width="stretch")
elif modulo.startswith("4. matplotlib"):
    fig, ax = plt.subplots(figsize=(8,3)); ax.plot(list(VARILLAS_DB), [v["precio_var_12m"] for v in VARILLAS_DB.values()], marker="o"); st.pyplot(fig)
elif modulo.startswith("5. plotly"):
    x = np.array([v["d_mm"] for v in VARILLAS_DB.values()]); y = np.linspace(1, 50, 10); X, Y = np.meshgrid(x, y)
    st.plotly_chart(go.Figure(data=[go.Surface(x=X, y=Y, z=X*Y)]), width="stretch")
elif modulo.startswith("6. scipy"):
    hull = ConvexHull(np.array([[0,0],[15,1],[18,12],[2,11]])); st.metric("Área m²", f"{hull.volume:.2f}")
elif modulo.startswith("7. sympy"):
    x = sp.Symbol("x", positive=True); n = st.slider("Tramos", 2, 20, 8); st.latex(sp.latex(sp.solve(sp.Eq(n*x, 12), x)[0]))
elif modulo.startswith("8. openpyxl"):
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(["Item","Cant","Precio","Total"]); ws.append(["Varilla 12mm",10,10.2,"=B2*C2"])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0); st.download_button("Excel", buf, "proforma.xlsx")
elif modulo.startswith("9. sqlite3"):
    conn = sqlite3.connect("kardex_materiales.db"); conn.execute("CREATE TABLE IF NOT EXISTS mov(item TEXT, cant REAL)")
    item = st.selectbox("Item", list(VARILLAS_DB)); cant = st.number_input("Cant", value=5.0)
    if st.button("Guardar"): conn.execute("INSERT INTO mov VALUES (?,?)", (item, cant)); conn.commit()
    st.dataframe(pd.read_sql_query("SELECT * FROM mov", conn), width="stretch"); conn.close()
elif modulo.startswith("10. fpdf2"):
    pdf = FPDF(); pdf.add_page(); pdf.set_font("Helvetica","B",14); pdf.cell(0,10,"CATO S.C - PROFORMA")
    st.download_button("PDF", bytes(pdf.output()), "cotizacion.pdf")
elif modulo.startswith("11. ezdxf"):
    doc = ezdxf.new("R2010"); doc.modelspace().add_circle((0,0), 0.3); s = io.StringIO(); doc.write(s)
    st.download_button("DXF", s.getvalue().encode(), "detalle.dxf")
elif modulo.startswith("12. shapely"):
    r = st.slider("Retiro m", 0.0, 4.0, 1.5); lote = Polygon([(0,0),(20,0),(20,15),(0,15)]); st.metric("Útil m²", f"{lote.buffer(-r).area:.1f}")
elif modulo.startswith("13. anastruct"):
    luz = st.slider("Luz m", 2.0, 8.0, 5.0); q = st.slider("Carga kN/m", 5.0, 40.0, 15.0)
    if ANASTRUCT_OK:
        ss = SystemElements(); ss.add_element([[0,0],[luz,0]]); ss.add_support_hinged(1); ss.add_support_roll(2); ss.q_load(-q,1); ss.solve()
        fig = ss.show_bending_moment(show=False)
        st.pyplot(fig if fig is not None else plt.gcf())
    else:
        x = np.linspace(0, luz, 50); fig, ax = plt.subplots(); ax.plot(x, q*x*(luz-x)/2); st.pyplot(fig)
elif modulo.startswith("14. scikit-learn"):
    X = np.array([[v["d_mm"]] for v in VARILLAS_DB.values()]); y = np.array([v["precio_var_12m"] for v in VARILLAS_DB.values()])
    m = LinearRegression().fit(X, y); d = st.slider("mm", 6.0, 28.0, 14.0); st.metric("Precio $", f"{m.predict([[d]])[0]:.2f}")
else:
    st.success('Recomendación: Varilla 12 mm (1/2") o PVC 110 mm con accesorios.')
mostrar_motor("Cálculo técnico", "Datos reales de catálogo", "st.sidebar.selectbox(...)")
