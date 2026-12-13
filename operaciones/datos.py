"""SQLite demo database for a fictional bike-parts distributor ("Rueda Norte").

All data is invented. The database is created and seeded on first use.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_POR_DEFECTO = RAIZ / "datos" / "ops.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    referencia TEXT PRIMARY KEY,
    cliente TEXT NOT NULL,
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL,
    transportista TEXT,
    seguimiento TEXT,
    importe_eur REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stock (
    sku TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    unidades INTEGER NOT NULL,
    reposicion TEXT
);
CREATE TABLE IF NOT EXISTS triajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correo_id TEXT NOT NULL,
    categoria TEXT NOT NULL,
    prioridad TEXT NOT NULL,
    resumen TEXT NOT NULL,
    borrador TEXT NOT NULL,
    escalar INTEGER NOT NULL,
    creado TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS llamadas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correo_id TEXT NOT NULL,
    modelo TEXT NOT NULL,
    entrada INTEGER NOT NULL,
    salida INTEGER NOT NULL,
    cache_lectura INTEGER NOT NULL,
    cache_escritura INTEGER NOT NULL,
    coste_usd REAL NOT NULL,
    creado TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

PEDIDOS = [
    ("RN-10231", "taller.ebro@example.com", "2026-12-02", "entregado", "SEUR", "SE7781230", 412.50),
    ("RN-10244", "bicis.moncayo@example.com", "2026-12-05", "en reparto", "GLS", "GL55120934", 89.90),
    ("RN-10257", "ciclos.delta@example.com", "2026-12-08", "preparando", None, None, 1260.00),
    ("RN-10262", "rutas.pirineo@example.com", "2026-12-09", "incidencia transporte", "SEUR", "SE7790011", 238.40),
    ("RN-10270", "taller.ebro@example.com", "2026-12-10", "cancelado", None, None, 54.00),
]

STOCK = [
    ("CAD-11V-HG", "Cadena 11 velocidades HG", 140, None),
    ("CUB-29-TR", "Cubierta 29x2.25 tubeless", 0, "2026-12-19"),
    ("PAS-DISC-R", "Pastillas de freno de disco resina", 62, None),
    ("CAS-11-46", "Cassette 11-46 11v", 4, "2027-01-08"),
    ("MAN-ERG", "Puños ergonómicos", 210, None),
]


def ruta_db() -> Path:
    return Path(os.environ.get("OPS_DB", RUTA_POR_DEFECTO))


def conectar(ruta: Path | None = None) -> sqlite3.Connection:
    ruta = ruta or ruta_db()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nueva = not ruta.exists()
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    if nueva:
        con.executemany("INSERT INTO pedidos VALUES (?,?,?,?,?,?,?)", PEDIDOS)
        con.executemany("INSERT INTO stock VALUES (?,?,?,?)", STOCK)
        con.commit()
    return con
