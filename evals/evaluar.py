"""Runs the agent over the inbox on a throwaway database and scores it against evals/esperado.json.

Costs real tokens (about 6 emails per run). Prints accuracy and cost per email.
    python evals/evaluar.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def puntuar(esperado: dict, triaje: dict | None, usadas: list[str]) -> dict:
    """Pure scoring of one email: category, escalation and required tools."""
    if triaje is None:
        return {"categoria": False, "escalar": False, "herramientas": False}
    return {
        "categoria": triaje["categoria"] == esperado["categoria"],
        "escalar": bool(triaje["escalar"]) == esperado["escalar"],
        "herramientas": all(h in usadas for h in esperado["debe_usar"]),
    }


def main() -> None:
    os.environ["OPS_DB"] = str(Path(tempfile.mkdtemp()) / "eval.db")
    import agente  # after OPS_DB so the agent and its MCP subprocess use the throwaway DB

    esperado = json.loads((RAIZ / "evals" / "esperado.json").read_text(encoding="utf-8"))
    correos = agente.cargar([])
    resultados = {r.correo_id: r for r in asyncio.run(agente.procesar(correos))}

    con = sqlite3.connect(os.environ["OPS_DB"])
    con.row_factory = sqlite3.Row
    totales = {"categoria": 0, "escalar": 0, "herramientas": 0}
    print(f"{'email':6} {'cat':4} {'esc':4} {'tools':6} cost")
    for cid, esp in esperado.items():
        fila = con.execute("SELECT * FROM triajes WHERE correo_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
        r = resultados.get(cid)
        p = puntuar(esp, dict(fila) if fila else None, r.herramientas if r else [])
        for k in totales:
            totales[k] += p[k]
        marca = lambda ok: "ok " if ok else "XX "
        print(f"{cid:6} {marca(p['categoria'])}  {marca(p['escalar'])}  {marca(p['herramientas'])}   ${r.coste_usd if r else 0:.4f}")
    n = len(esperado)
    coste = sum(r.coste_usd for r in resultados.values())
    print(f"\ncategory {totales['categoria']}/{n} · escalation {totales['escalar']}/{n} · tools {totales['herramientas']}/{n}")
    print(f"model {agente.MODELO} · effort {agente.ESFUERZO} · ${coste:.4f} total · ${coste / n:.4f} per email")


if __name__ == "__main__":
    main()
