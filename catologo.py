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
        return pd.read_sql_query(
            "SELECT codigo, nombre, categoria, unidad, precio_unitario FROM materiales ORDER BY codigo",
            conn,
        )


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