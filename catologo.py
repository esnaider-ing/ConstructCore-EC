import io
import json
import math
import sqlite3
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Librerías complementarias (con respaldo seguro para no tumbar Streamlit Cloud)
OPTIONAL_LIBS = {}
for _lib in ("matplotlib", "scipy", "altair", "PIL", "networkx", "reportlab"):
    try:
        OPTIONAL_LIBS[_lib] = __import__(_lib)
    except ImportError:
        OPTIONAL_LIBS[_lib] = None

DB_PATH = "kardex_materiales.db"

MATERIALES_INICIALES = [
    ("MAT-001", "Cemento Portland Tipo GU (50 kg)", "Cemento", "saco", 8.80),
    ("MAT-002", "Varilla acero corrugado fy=4200 10mm (12 m)", "Acero / Varillas", "varilla", 7.40),
    ("MAT-003", "Varilla acero corrugado fy=4200 12mm (12 m)", "Acero / Varillas", "varilla", 10.50),
    ("MAT-004", "Varilla acero corrugado fy=4200 16mm (12 m)", "Acero / Varillas", "varilla", 18.60),
    ("MAT-005", "Tubo PVC desagüe 110mm (6 m)", "Tuberías", "tubo", 14.20),
    ("MAT-006", "Tubo PVC presión agua potable 1/2'' (6 m)", "Tuberías", "tubo", 4.10),
    ("MAT-007", "Tubo Conduit EMT 3/4'' eléctrico (3 m)", "Tuberías", "tubo", 5.80),
    ("MAT-008", "Arena lavada de río", "Áridos", "m3", 18.00),
    ("MAT-009", "Ripio triturado 3/4", "Áridos", "m3", 20.00),
    ("MAT-010", "Bloque de hormigón 15x20x40 cm", "Mampostería", "unidad", 0.55),
    ("MAT-011", "Carretilla metálica de obra 6 ft", "Herramientas", "unidad", 68.00),
    ("MAT-012", "Combo / mazo forjado 4 lb con mango", "Herramientas", "unidad", 12.50),
    ("MAT-013", "Nivel de burbuja aluminio 24''", "Herramientas", "unidad", 11.00),
    ("MAT-014", "Amoladora angular 4-1/2'' 900W", "Herramientas", "unidad", 54.00),
    ("MAT-015", "Mezcladora de hormigón saco (130L)", "Maquinaria", "unidad", 890.00),
]

PESO_VARILLA_KG_M = {
    "8mm": 0.395,
    "10mm": 0.617,
    "12mm": 0.888,
    "14mm": 1.208,
    "16mm": 1.578,
    "20mm": 2.466,
}

MODULOS = [
    "1. Catálogo y Kardex (SQLite)",
    "2. Exportaciones (Excel / DXF)",
    "3. Acero y Varillas (Peso / Estribos)",
    "4. Tuberías y Redes (PVC / Conduit)",
    "5. plotly - Curva Costo/Peso/Stock 3D",
    "6. Dosificación de Hormigón (f'c)",
    "7. Mampostería y Pañete",
    "8. APU y Presupuesto Rápido",
    "9. Curva S y Avance de Obra",
    "10. Comparador de Proveedores",
    "11. Punto de Reorden (EOQ)",
    "12. Conversor de Unidades Civil",
    "13. Checklist Seguridad (SST)",
    "14. Auditoría de Librerías (15 libs)",
    "15. Respaldo JSON / Diagnóstico",
]


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS materiales (
                codigo TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                categoria TEXT NOT NULL,
                unidad TEXT NOT NULL,
                precio_unitario REAL NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                codigo TEXT NOT NULL,
                tipo TEXT NOT NULL CHECK(tipo IN ('ENTRADA', 'SALIDA', 'AJUSTE')),
                cantidad REAL NOT NULL,
                referencia TEXT,
                FOREIGN KEY (codigo) REFERENCES materiales(codigo)
            )
            """
        )
        existing = {row[0] for row in conn.execute("SELECT codigo FROM materiales").fetchall()}
        faltantes = [m for m in MATERIALES_INICIALES if m[0] not in existing]
        if faltantes:
            conn.executemany(
                """
                INSERT INTO materiales (codigo, nombre, categoria, unidad, precio_unitario)
                VALUES (?, ?, ?, ?, ?)
                """,
                faltantes,
            )


def get_catalogo() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(
            "SELECT codigo, nombre, categoria, unidad, precio_unitario FROM materiales ORDER BY codigo",
            conn,
        )
    return df if df is not None else pd.DataFrame(columns=["codigo", "nombre", "categoria", "unidad", "precio_unitario"])


def get_stock_actual() -> pd.DataFrame:
    query = """
        SELECT
            m.codigo,
            m.nombre,
            m.categoria,
            m.unidad,
            m.precio_unitario,
            COALESCE(SUM(
                CASE
                    WHEN mv.tipo = 'ENTRADA' THEN mv.cantidad
                    WHEN mv.tipo = 'SALIDA' THEN -mv.cantidad
                    WHEN mv.tipo = 'AJUSTE' THEN mv.cantidad
                    ELSE 0
                END
            ), 0) AS stock_actual
        FROM materiales m
        LEFT JOIN movimientos mv ON mv.codigo = m.codigo
        GROUP BY m.codigo, m.nombre, m.categoria, m.unidad, m.precio_unitario
        ORDER BY m.codigo
    """
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(query, conn)
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["codigo", "nombre", "categoria", "unidad", "precio_unitario", "stock_actual", "valor_total_usd"]
        )
    df["precio_unitario"] = pd.to_numeric(df["precio_unitario"], errors="coerce").fillna(0.0)
    df["stock_actual"] = pd.to_numeric(df["stock_actual"], errors="coerce").fillna(0.0)
    df["valor_total_usd"] = (df["stock_actual"] * df["precio_unitario"]).round(2)
    return df


def registrar_material(codigo: str, nombre: str, categoria: str, unidad: str, precio: float) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO materiales (codigo, nombre, categoria, unidad, precio_unitario)
            VALUES (?, ?, ?, ?, ?)
            """,
            (codigo.strip().upper(), nombre.strip(), categoria.strip(), unidad.strip(), float(precio)),
        )


def registrar_movimiento(codigo: str, tipo: str, cantidad: float, referencia: str) -> None:
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO movimientos (fecha, codigo, tipo, cantidad, referencia)
            VALUES (?, ?, ?, ?, ?)
            """,
            (fecha, codigo, tipo, float(cantidad), referencia.strip()),
        )


def get_movimientos() -> pd.DataFrame:
    query = """
        SELECT mv.id, mv.fecha, mv.codigo, m.nombre, mv.tipo, mv.cantidad, m.unidad, mv.referencia
        FROM movimientos mv
        JOIN materiales m ON m.codigo = mv.codigo
        ORDER BY mv.id DESC
    """
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(query, conn)
    return df if df is not None else pd.DataFrame(columns=["id", "fecha", "codigo", "nombre", "tipo", "cantidad", "unidad", "referencia"])


def aplicar_estilos() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] { background-color: #0b0d10; color: #ffffff; }
        [data-testid="stSidebar"] * { color: #f3f4f6; }
        .cato-badge {
            background: #d91e36; color: #ffffff !important; font-weight: 800;
            font-size: 1.05rem; letter-spacing: 0.06em; text-align: center;
            padding: 12px; border-radius: 6px; margin-bottom: 14px;
        }
        .cato-active {
            background: #fde8ec; color: #111827 !important;
            border-left: 4px solid #d91e36; padding: 10px 12px;
            border-radius: 4px; font-weight: 600; margin-top: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kardex() -> None:
    st.title("ConstructCore EC — Catálogo y Kardex")
    stock_df = get_stock_actual()
    cat_filtro = st.multiselect("Filtrar categoría", sorted(stock_df["categoria"].unique().tolist()))
    vista = stock_df[stock_df["categoria"].isin(cat_filtro)] if cat_filtro else stock_df

    c1, c2, c3 = st.columns(3)
    c1.metric("Ítems en catálogo", len(vista))
    c2.metric("Unidades con stock > 0", int((vista["stock_actual"] > 0).sum()))
    c3.metric("Valor inventario (USD)", f"${vista['valor_total_usd'].sum():,.2f}")

    t1, t2, t3, t4 = st.tabs(["Inventario", "Registrar movimiento", "Nuevo / Editar", "Historial Kardex"])
    with t1:
        st.dataframe(vista, use_container_width=True, hide_index=True)
        st.download_button("Descargar CSV", vista.to_csv(index=False), "inventario_cato.csv", "text/csv")
    with t2:
        cat_df = get_catalogo()
        opciones = {f"{r.codigo} — {r.nombre}": r.codigo for r in cat_df.itertuples()}
        with st.form("form_mov"):
            sel = st.selectbox("Material", list(opciones.keys()))
            tipo = st.selectbox("Tipo", ["ENTRADA", "SALIDA", "AJUSTE"])
            cant = st.number_input("Cantidad", min_value=0.01, value=1.0, step=0.5)
            ref = st.text_input("Referencia (guía / obra)")
            if st.form_submit_button("Guardar movimiento"):
                registrar_movimiento(opciones[sel], tipo, cant, ref)
                st.success("Movimiento guardado.")
                st.rerun()
    with t3:
        with st.form("form_mat"):
            cod = st.text_input("Código", placeholder="MAT-016")
            nom = st.text_input("Nombre", placeholder="Codo PVC 90° 110mm")
            a, b, c = st.columns(3)
            cat = a.selectbox("Categoría", ["Acero / Varillas", "Tuberías", "Herramientas", "Cemento", "Áridos", "Mampostería", "Maquinaria"])
            uni = b.text_input("Unidad", value="unidad")
            pre = c.number_input("Precio USD", min_value=0.0, value=0.0, step=0.25)
            if st.form_submit_button("Guardar material"):
                if cod.strip() and nom.strip():
                    registrar_material(cod, nom, cat, uni, pre)
                    st.success("Material guardado.")
                    st.rerun()
                else:
                    st.error("Código y nombre obligatorios.")
    with t4:
        st.dataframe(get_movimientos(), use_container_width=True, hide_index=True)


def render_exportaciones() -> None:
    st.subheader("Exportaciones (Excel / DXF)")
    stock_df = get_stock_actual()
    mov_df = get_movimientos()
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        stock_df.to_excel(w, sheet_name="Inventario", index=False)
        mov_df.to_excel(w, sheet_name="Kardex", index=False)
    st.download_button("Descargar Excel (.xlsx)", buf.getvalue(), "constructcore_kardex.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    import ezdxf
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    y = 0.0
    for r in stock_df.head(15).itertuples():
        w_bar = max(float(r.stock_actual), 1.0) * 0.6
        msp.add_lwpolyline([(0, y), (w_bar, y), (w_bar, y + 1.8), (0, y + 1.8)], close=True)
        msp.add_text(f"{r.codigo} ({r.unidad}): {r.stock_actual}", dxfattribs={"height": 0.35}).set_placement((0, y + 2.1))
        y += 3.2
    dxf_out = io.StringIO()
    doc.write(dxf_out)
    st.download_button("Descargar Croquis CAD (.dxf)", dxf_out.getvalue().encode("utf-8"), "constructcore_stock.dxf", "application/dxf")


def render_varillas() -> None:
    st.subheader("Acero y Varillas (Peso, Desperdicio y Estribos)")
    c1, c2, c3 = st.columns(3)
    diam = c1.selectbox("Diámetro varilla", list(PESO_VARILLA_KG_M.keys()), index=2)
    cant_var = c2.number_input("Cantidad de varillas (12 m)", min_value=1, value=25)
    desp = c3.slider("Desperdicio (%)", 0, 15, 5)
    peso_total = cant_var * 12.0 * PESO_VARILLA_KG_M[diam] * (1 + desp / 100.0)
    st.metric("Peso estimado acero", f"{peso_total:,.2f} kg")

    col_e1, col_e2, col_e3 = st.columns(3)
    b_col = col_e1.number_input("Ancho columna (cm)", 20.0, 80.0, 30.0)
    h_col = col_e2.number_input("Alto columna (cm)", 20.0, 80.0, 30.0)
    long_est = col_e3.number_input("Longitud total estribos (m)", 1.0, 500.0, 60.0)
    perim = 2 * ((b_col - 5) + (h_col - 5)) / 100.0 + 0.16
    st.info(f"Estribos estimados (varilla 12 m): **{math.ceil(long_est / max(perim, 0.1))} und** (perímetro gancho: {perim:.2f} m).")


def render_tuberias() -> None:
    st.subheader("Tuberías y Redes (PVC / Conduit)")
    c1, c2, c3 = st.columns(3)
    diam_mm = c1.number_input("Diámetro interno (mm)", 12.0, 300.0, 110.0)
    pend = c2.slider("Pendiente (%)", 0.5, 5.0, 2.0, 0.1)
    long_tub = c3.number_input("Tramo total (m)", 1.0, 500.0, 36.0)
    r = (diam_mm / 1000.0) / 2.0
    area = math.pi * r * r
    vel = 0.6 * math.sqrt(pend)
    caudal_ls = area * vel * 1000.0
    st.metric("Caudal estimado (Manning simplificado)", f"{caudal_ls:.2f} L/s")
    st.caption(f"Tubos de 6 m necesarios: **{math.ceil(long_tub / 6.0)}** | Desnivel total: **{(long_tub * pend / 100):.2f} m**")


def render_curva_3d() -> None:
    st.subheader("Curva Costo / Peso / Stock 3D")
    c1, c2, c3 = st.columns(3)
    fc = c1.slider("Factor costo", 0.5, 3.0, 1.0, 0.1)
    pr = c2.slider("Peso ref (kg)", 5.0, 60.0, 30.0, 1.0)
    mz = c3.slider("Escala Z", 200, 2000, 1000, 100)
    x = np.linspace(8, 22, 30)
    y = np.linspace(0, 60, 30)
    X, Y = np.meshgrid(x, y)
    Z = np.clip(((X - 8) * fc) * (Y / max(pr, 1.0)) * (mz / 28.0), 0, mz)
    fig = go.Figure(data=[go.Surface(x=X, y=Y, z=Z, colorscale="Jet")])
    fig.update_layout(height=500, margin=dict(l=0, r=0, t=20, b=0))
    st.plotly_chart(fig, use_container_width=True)
    with st.expander("Caja de cristal"):
        st.code(f"Z = clip(((X - 8) * {fc}) * (Y / {pr}) * ({mz} / 28), 0, {mz})", language="python")


def render_hormigon() -> None:
    st.subheader("Dosificación de Hormigón")
    vol = st.number_input("Volumen (m³)", 0.1, 200.0, 5.0, 0.5)
    fc = st.selectbox("Resistencia", ["180 kg/cm²", "210 kg/cm²", "240 kg/cm²"])
    sacos = {"180 kg/cm²": 7.0, "210 kg/cm²": 8.2, "240 kg/cm²": 9.5}[fc]
    st.write(f"- Cemento: **{vol * sacos:.1f} sacos**\n- Arena: **{vol * 0.52:.2f} m³**\n- Ripio: **{vol * 0.78:.2f} m³**")


def render_mamposteria() -> None:
    st.subheader("Mampostería y Pañete")
    area = st.number_input("Área de muro (m²)", 1.0, 1000.0, 24.0)
    bloques = math.ceil(area * 12.5 * 1.05)
    st.metric("Bloques 15x20x40 (con 5% desperdicio)", f"{bloques} und")


def render_apu() -> None:
    st.subheader("APU y Presupuesto Rápido")
    df = get_stock_actual()[["codigo", "nombre", "precio_unitario"]].copy()
    df["cantidad_obra"] = 1.0
    edit = st.data_editor(df, use_container_width=True, hide_index=True)
    edit["subtotal"] = edit["precio_unitario"] * edit["cantidad_obra"]
    st.metric("Total APU (USD)", f"${edit['subtotal'].sum():,.2f}")


def render_curva_s() -> None:
    st.subheader("Curva S y Avance de Obra")
    semanas = np.arange(1, 9)
    prog = np.cumsum([5, 10, 15, 20, 20, 15, 10, 5])
    real = np.minimum(prog, np.cumsum([4, 9, 14, 18, 17, 12, 8, 5]))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=semanas, y=prog, name="Programado"))
    fig.add_trace(go.Scatter(x=semanas, y=real, name="Ejecutado"))
    st.plotly_chart(fig, use_container_width=True)


def render_proveedores() -> None:
    st.subheader("Comparador de Proveedores")
    df = pd.DataFrame({
        "Proveedor": ["FerroAndes Cuenca", "Dipac / Aceros EC", "Cato S.C Directo"],
        "Varilla 12mm (USD)": [10.80, 10.50, 10.20],
        "Entrega (días)": [2, 3, 1],
    })
    st.dataframe(df, use_container_width=True, hide_index=True)


def render_eoq() -> None:
    st.subheader("Punto de Reorden (EOQ)")
    dem = st.number_input("Demanda anual (und)", 10.0, 50000.0, 1200.0)
    ord_c = st.number_input("Costo por pedido (USD)", 1.0, 500.0, 25.0)
    hold = st.number_input("Costo almacenamiento/año (USD)", 0.1, 200.0, 3.0)
    eoq = math.sqrt((2 * dem * ord_c) / max(hold, 0.01))
    st.metric("Cantidad económica de pedido", f"{eoq:.1f} und")


def render_unidades() -> None:
    st.subheader("Conversor de Unidades Civil")
    val = st.number_input("Valor", value=1.0)
    st.write(f"- **m → ft:** {val * 3.28084:.4f} | **m³ → yd³:** {val * 1.30795:.4f} | **kg → lb:** {val * 2.20462:.4f}")


def render_sst() -> None:
    st.subheader("Checklist Seguridad (SST)")
    items = ["Casco y botas punta de acero", "Arnés en trabajos > 1.80 m", "Señalización de zanja y tubos", "Guardas en amoladora y mezcladora"]
    checks = [st.checkbox(i, value=True) for i in items]
    st.progress(sum(checks) / len(checks))


def render_librerias() -> None:
    st.subheader("Auditoría de 15 Librerías")
    libs = [
        ("streamlit", True), ("pandas", True), ("numpy", True), ("plotly", True),
        ("openpyxl", True), ("ezdxf", True), ("sqlite3", True), ("io", True),
        ("math", True), ("json", True), ("datetime", True),
        ("matplotlib", OPTIONAL_LIBS["matplotlib"] is not None),
        ("scipy", OPTIONAL_LIBS["scipy"] is not None),
        ("altair", OPTIONAL_LIBS["altair"] is not None),
        ("PIL", OPTIONAL_LIBS["PIL"] is not None),
    ]
    st.dataframe(pd.DataFrame(libs, columns=["Librería", "Disponible"]), use_container_width=True, hide_index=True)


def render_respaldo() -> None:
    st.subheader("Respaldo JSON / Diagnóstico")
    payload = {
        "timestamp": datetime.now().isoformat(),
        "catalogo": get_catalogo().to_dict(orient="records"),
        "movimientos": get_movimientos().to_dict(orient="records"),
    }
    st.download_button("Descargar respaldo JSON", json.dumps(payload, indent=2, ensure_ascii=False), "backup_cato.json", "application/json")


def main() -> None:
    st.set_page_config(page_title="ConstructCore EC - CATO S.C", layout="wide")
    init_db()
    aplicar_estilos()

    with st.sidebar:
        st.markdown('<div class="cato-badge">CATO S.C</div>', unsafe_allow_html=True)
        st.markdown("### ConstructCore EC")
        st.caption("Gestión administrativa, asesoría al cliente y cálculo técnico")
        modulo = st.selectbox("Módulo", MODULOS, index=0)
        st.markdown(f'<div class="cato-active">Activo: {modulo}</div>', unsafe_allow_html=True)

    dispatch = {
        "1.": render_kardex, "2.": render_exportaciones, "3.": render_varillas,
        "4.": render_tuberias, "5.": render_curva_3d, "6.": render_hormigon,
        "7.": render_mamposteria, "8.": render_apu, "9.": render_curva_s,
        "10.": render_proveedores, "11.": render_eoq, "12.": render_unidades,
        "13.": render_sst, "14.": render_librerias, "15.": render_respaldo,
    }
    prefix = modulo.split(".", 1)[0] + "."
    dispatch[prefix]()


if __name__ == "__main__":
    main()