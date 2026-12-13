"""Business tools. Plain functions: the MCP server exposes them and the tests call them directly.

None of them sends anything to a customer. The agent can only read data and
leave a triage record with a draft for a person to review.
"""
from __future__ import annotations

import json
from typing import Literal

from .datos import conectar
from .rag import indice

Categoria = Literal["estado_pedido", "stock", "devolucion", "incidencia_transporte", "factura", "otro"]
Prioridad = Literal["alta", "media", "baja"]


def buscar_pedido(referencia: str, remitente: str) -> str:
    """Only the sender's own orders. Someone else's reference answers exactly like a missing one,
    so an email cannot fish for other customers' data. `remitente` must come from trusted code, not the model."""
    with conectar() as con:
        fila = con.execute(
            "SELECT referencia, fecha, estado, transportista, seguimiento, importe_eur FROM pedidos"
            " WHERE referencia = ? AND lower(cliente) = lower(?)",
            (referencia.strip().upper(), remitente.strip()),
        ).fetchone()
    if not fila:
        return json.dumps({"encontrado": False, "referencia": referencia})
    return json.dumps({"encontrado": True, **dict(fila)}, ensure_ascii=False)


def consultar_stock(busqueda: str) -> str:
    patron = f"%{busqueda.strip()}%"
    with conectar() as con:
        filas = con.execute(
            "SELECT * FROM stock WHERE sku LIKE ? OR nombre LIKE ? ORDER BY nombre", (patron, patron)
        ).fetchall()
    return json.dumps([dict(f) for f in filas], ensure_ascii=False)


def buscar_politica(pregunta: str, k: int = 3) -> str:
    resultados = indice().buscar(pregunta, k=k)
    return json.dumps(
        [{"fuente": f.fuente, "texto": f.texto, "puntuacion": round(p, 2)} for f, p in resultados],
        ensure_ascii=False,
    )


def registrar_triaje(
    correo_id: str,
    categoria: Categoria,
    prioridad: Prioridad,
    resumen: str,
    borrador_respuesta: str,
    escalar_a_persona: bool,
) -> str:
    with conectar() as con:
        cur = con.execute(
            "INSERT INTO triajes (correo_id, categoria, prioridad, resumen, borrador, escalar) VALUES (?,?,?,?,?,?)",
            (correo_id, categoria, prioridad, resumen, borrador_respuesta, int(escalar_a_persona)),
        )
    return json.dumps({"registrado": True, "triaje_id": cur.lastrowid})
