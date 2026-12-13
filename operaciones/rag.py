"""Minimal retrieval over the policy documents: paragraph chunks ranked with BM25.

No vector database on purpose: for a few dozen chunks BM25 is exact, free and
explainable. The interface (`buscar`) is what a vector store would replace.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs" / "politicas"

VACIAS = set("""a al algo como con de del el en es esta este la las lo los me mi no o para pero por que se si sin su sus te tu un una uno y ya hay he ha mas muy""".split())


@dataclass(frozen=True)
class Fragmento:
    fuente: str
    texto: str


def normalizar(texto: str) -> list[str]:
    sin_tildes = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    palabras = re.findall(r"[a-z0-9]+", sin_tildes)
    return [p[:-1] if len(p) > 4 and p.endswith("s") else p for p in palabras if p not in VACIAS]


def trocear(carpeta: Path = DOCS) -> list[Fragmento]:
    fragmentos = []
    for archivo in sorted(carpeta.glob("*.md")):
        for parrafo in archivo.read_text(encoding="utf-8").split("\n\n"):
            parrafo = parrafo.strip()
            if parrafo and not parrafo.startswith("#"):
                fragmentos.append(Fragmento(archivo.stem, parrafo))
    return fragmentos


class Indice:
    def __init__(self, fragmentos: list[Fragmento], k1: float = 1.5, b: float = 0.75):
        self.fragmentos = fragmentos
        self.tokens = [normalizar(f.texto) for f in fragmentos]
        self.media = sum(map(len, self.tokens)) / max(len(self.tokens), 1)
        n = len(self.tokens)
        df = Counter(t for doc in self.tokens for t in set(doc))
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.k1, self.b = k1, b

    def puntuar(self, consulta: list[str], i: int) -> float:
        doc = self.tokens[i]
        frec = Counter(doc)
        total = 0.0
        for t in consulta:
            if t not in frec:
                continue
            f = frec[t]
            total += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.media))
        return total

    def buscar(self, pregunta: str, k: int = 3) -> list[tuple[Fragmento, float]]:
        consulta = normalizar(pregunta)
        puntos = [(self.fragmentos[i], self.puntuar(consulta, i)) for i in range(len(self.fragmentos))]
        return [p for p in sorted(puntos, key=lambda x: -x[1]) if p[1] > 0][:k]


@lru_cache(maxsize=1)
def indice() -> Indice:
    return Indice(trocear())
