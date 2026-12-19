import io
import sqlite3
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DB_PATH = "kardex_materiales.db"

MATERIALES_INICIALES = [
    ("MAT-001", "Cemento Portland Tipo GU (50 kg)", "Cemento", "saco", 8.80),
    ("MAT-002", "Acero corrugado fy=4200 kg/cm2 12mm (12 m)", "Acero", "varilla", 10.50),
    ("MAT-003", "Arena lavada de río", "Áridos", "m3", 18.00),
    ("MAT-004", "Ripio triturado 3/4", "Áridos", "m3", 20.00),
    ("MAT-005", "Bloque de hormigón 15x20x40 cm", "Mampostería", "unidad", 0.55),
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
        count = conn.execute("SELECT COUNT(*) FROM materiales").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO materiales (codigo, nombre, categoria, unidad, precio_unitario)
                VALUES (?, ?, ?, ?, ?)
                """,
                MATERIALES_INICIALES,
            )


def get_catalogo() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(
            "SELECT codigo, nombre, categoria, unidad, precio_unitario FROM materiales ORDER BY codigo",
            conn,
        )
    if df is None:
        return pd.DataFrame(columns=["codigo", "nombre", "categoria", "unidad", "precio_unitario"])
    return df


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
            columns=[
                "codigo",
                "nombre",
                "categoria",
                "unidad",
                "precio_unitario",
                "stock_actual",
                "valor_total_usd",
            ]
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
        SELECT
            mv.id,
            mv.fecha,
            mv.codigo,
            m.nombre,
            mv.tipo,
            mv.cantidad,
            m.unidad,
            mv.referencia
        FROM movimientos mv
        JOIN materiales m ON m.codigo = mv.codigo
        ORDER BY mv.id DESC
    """
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(query, conn)
    if df is None:
        return pd.DataFrame(
            columns=["id", "fecha", "codigo", "nombre", "tipo", "cantidad", "unidad", "referencia"]
        )
    return df


def aplicar_estilos() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {
            background-color: #0b0d10;
            color: #ffffff;
        }
        [data-testid="stSidebar"] * {
            color: #f3f4f6;
        }
        .cato-badge {
            background: #d91e36;
            color: #ffffff !important;
            font-weight: 800;
            font-size: 1.05rem;
            letter-spacing: 0.06em;
            text-align: center;
            padding: 12px;
            border-radius: 6px;
            margin-bottom: 14px;
        }
        .cato-active {
            background: #fde8ec;
            color: #111827 !important;
            border-left: 4px solid #d91e36;
            padding: 10px 12px;
            border-radius: 4px;
            font-weight: 600;
            margin-top: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_curva_3d() -> None:
    st.subheader("Curva Costo / Peso / Stock 3D")

    col1, col2, col3 = st.columns(3)
    factor_costo = col1.slider("Factor costo (USD/u)", 0.5, 3.0, 1.0, 0.1)
    peso_ref = col2.slider("Peso de referencia (kg)", 5.0, 60.0, 30.0, 1.0)
    max_z = col3.slider("Escala máxima Z", 200, 2000, 1000, 100)

    x = np.linspace(8, 22, 30)
    y = np.linspace(0, 60, 30)
    X, Y = np.meshgrid(x, y)
    Z = np.clip(((X - 8) * factor_costo) * (Y / max(peso_ref, 1.0)) * (max_z / 28.0), 0, max_z)

    fig = go.Figure(data=[go.Surface(x=X, y=Y, z=Z, colorscale="Jet")])
    fig.update_layout(
        height=540,
        scene=dict(
            xaxis_title="x (precio / calibre)",
            yaxis_title="y (stock / masa)",
            zaxis_title="z (valorización)",
        ),
        margin=dict(l=0, r=0, t=20, b=0),
    )
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Caja de cristal"):
        st.write("Modelo de superficie paramétrica para inspección visual de costo, peso y stock.")
        st.code(
            f"Z = clip(((X - 8) * {factor_costo}) * (Y / {peso_ref}) * ({max_z} / 28), 0, {max_z})",
            language="python",
        )


def render_kardex() -> None:
    st.title("ConstructCore EC — Catálogo y Kardex")
    stock_df = get_stock_actual()

    c1, c2, c3 = st.columns(3)
    c1.metric("Ítems en catálogo", len(stock_df))
    c2.metric("Unidades con stock > 0", int((stock_df["stock_actual"] > 0).sum()))
    c3.metric("Valor inventario (USD)", f"${stock_df['valor_total_usd'].sum():,.2f}")

    tab_stock, tab_mov, tab_alta, tab_hist = st.tabs(
        ["Inventario / Stock", "Registrar movimiento", "Nuevo / Editar material", "Historial Kardex"]
    )

    with tab_stock:
        st.dataframe(stock_df, use_container_width=True, hide_index=True)
        buf = io.StringIO()
        stock_df.to_csv(buf, index=False)
        st.download_button(
            "Descargar inventario (CSV)",
            data=buf.getvalue(),
            file_name="inventario_constructcore_ec.csv",
            mime="text/csv",
        )

    with tab_mov:
        cat_df = get_catalogo()
        if cat_df.empty:
            st.warning("Primero agrega un material.")
        else:
            opciones = {f"{r.codigo} — {r.nombre}": r.codigo for r in cat_df.itertuples()}
            with st.form("form_mov"):
                sel = st.selectbox("Material", list(opciones.keys()))
                tipo = st.selectbox("Tipo de movimiento", ["ENTRADA", "SALIDA", "AJUSTE"])
                cantidad = st.number_input("Cantidad", min_value=0.01, value=1.0, step=0.5)
                referencia = st.text_input("Referencia (guía, obra, factura)")
                if st.form_submit_button("Guardar movimiento"):
                    registrar_movimiento(opciones[sel], tipo, cantidad, referencia)
                    st.success("Movimiento registrado.")
                    st.rerun()

    with tab_alta:
        with st.form("form_mat"):
            codigo = st.text_input("Código", placeholder="MAT-006")
            nombre = st.text_input("Nombre del material", placeholder="Tubería PVC desagüe 110mm x 6m")
            col_a, col_b, col_c = st.columns(3)
            categoria = col_a.text_input("Categoría", value="Instalaciones")
            unidad = col_b.text_input("Unidad", value="tubo")
            precio = col_c.number_input("Precio unitario (USD)", min_value=0.0, value=0.0, step=0.1)
            if st.form_submit_button("Guardar material"):
                if not codigo.strip() or not nombre.strip():
                    st.error("Código y nombre son obligatorios.")
                else:
                    registrar_material(codigo, nombre, categoria, unidad, precio)
                    st.success("Material guardado en el catálogo.")
                    st.rerun()

    with tab_hist:
        mov_df = get_movimientos()
        st.dataframe(mov_df, use_container_width=True, hide_index=True)


def render_exportaciones() -> None:
    st.subheader("Exportaciones (Excel / DXF)")
    stock_df = get_stock_actual()
    mov_df = get_movimientos()

    excel_buf = io.BytesIO()
    with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
        stock_df.to_excel(writer, sheet_name="Inventario", index=False)
        mov_df.to_excel(writer, sheet_name="Kardex", index=False)

    st.download_button(
        "Descargar reporte Excel (.xlsx)",
        data=excel_buf.getvalue(),
        file_name="constructcore_kardex.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    try:
        import ezdxf

        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        y = 0.0
        for r in stock_df.itertuples():
            ancho = max(float(r.stock_actual), 1.0) * 0.5
            msp.add_lwpolyline([(0, y), (ancho, y), (ancho, y + 2.0), (0, y + 2.0)], close=True)
            msp.add_text(
                f"{r.codigo}: {r.stock_actual} {r.unidad}",
                dxfattribs={"height": 0.4},
            ).set_placement((0, y + 2.3))
            y += 3.5

        dxf_io = io.StringIO()
        doc.write(dxf_io)
        st.download_button(
            "Descargar croquis CAD (.dxf)",
            data=dxf_io.getvalue().encode("utf-8"),
            file_name="constructcore_stock.dxf",
            mime="application/dxf",
        )
    except Exception as exc:
        st.warning(f"No se pudo generar DXF: {exc}")


def main() -> None:
    st.set_page_config(page_title="ConstructCore EC - CATO S.C", layout="wide")
    init_db()
    aplicar_estilos()

    with st.sidebar:
        st.markdown('<div class="cato-badge">CATO S.C</div>', unsafe_allow_html=True)
        st.markdown("### ConstructCore EC")
        st.caption("Gestión administrativa, asesoría al cliente y cálculo técnico")
        modulo = st.selectbox(
            "Módulo",
            [
                "5. plotly - Curva Costo/Peso/Stock 3D",
                "1. Catálogo y Kardex (SQLite)",
                "2. Exportaciones (Excel / DXF)",
            ],
        )
        st.markdown(f'<div class="cato-active">Activo: {modulo}</div>', unsafe_allow_html=True)

    if modulo.startswith("5."):
        render_curva_3d()
    elif modulo.startswith("1."):
        render_kardex()
    else:
        render_exportaciones()


if __name__ == "__main__":
    main()