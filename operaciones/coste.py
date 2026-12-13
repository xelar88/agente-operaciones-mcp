"""Per-call token and cost metering. Every model response is recorded, so cost per
processed email is a query, not a guess.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .datos import conectar

# USD per million tokens: (input, output). Cache reads bill at 5 % of input,
# 5-minute cache writes at 125 %. Update when prices change.
PRECIOS = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def coste_usd(modelo: str, entrada: int, salida: int, cache_lectura: int = 0, cache_escritura: int = 0) -> float:
    if modelo not in PRECIOS:
        raise KeyError(f"Sin precio para {modelo}: añádelo a PRECIOS")
    p_in, p_out = PRECIOS[modelo]
    return (entrada * p_in + salida * p_out + cache_lectura * p_in * 0.05 + cache_escritura * p_in * 1.25) / 1_000_000


@dataclass
class Contador:
    correo_id: str
    llamadas: int = 0
    coste: float = 0.0
    tokens: dict = field(default_factory=lambda: {"entrada": 0, "salida": 0, "cache_lectura": 0, "cache_escritura": 0})

    def registrar(self, modelo: str, uso) -> float:
        valores = {
            "entrada": uso.input_tokens or 0,
            "salida": uso.output_tokens or 0,
            "cache_lectura": getattr(uso, "cache_read_input_tokens", 0) or 0,
            "cache_escritura": getattr(uso, "cache_creation_input_tokens", 0) or 0,
        }
        euros = coste_usd(modelo, **valores)
        for k, v in valores.items():
            self.tokens[k] += v
        self.llamadas += 1
        self.coste += euros
        with conectar() as con:
            con.execute(
                "INSERT INTO llamadas (correo_id, modelo, entrada, salida, cache_lectura, cache_escritura, coste_usd)"
                " VALUES (?,?,?,?,?,?,?)",
                (self.correo_id, modelo, *valores.values(), euros),
            )
        return euros
