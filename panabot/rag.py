"""RAG pequeño sobre la base de conocimiento.

Chunking: una sección (## título) = un fragmento, porque cada sección es una unidad de
significado (una receta, una lista de precios, un proceso) y partirla mezclaría pasos.
Recuperación: BM25 léxico, sin dependencias ni API. Con 10 fragmentos un índice vectorial no
aporta precisión y sí agrega un servicio más que puede fallar en la demo. Se deja la interfaz
lista para cambiar a embeddings (por ejemplo con Ollama) si la base crece.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from .config import CONOCIMIENTO

STOPWORDS = set(
    "a al algo con cual cuales cuanto cuanta cuantos como cómo de del el en es esta este la las lo los me mi "
    "para por que qué se si su sus te tu un una uno y o hay son ser cuál cuánto cuánta dime dame sobre "
    "tiene tienen hace hacer favor quiero saber puedes".split()
)
SINONIMOS = {"cuesta": "precio", "cuestan": "precio", "vale": "precio", "valen": "precio", "costo": "precio",
             "precios": "precio", "receta": "receta", "preparan": "preparacion", "prepara": "preparacion",
             "buñuelos": "buñuelo", "bunuelos": "bunuelo",
             "cerrar": "cierre", "cierro": "cierre", "entregar": "entrega", "abrir": "apertura", "abro": "apertura",
             "limpiar": "limpieza", "aseo": "limpieza", "higiene": "inocuidad", "horario": "horario",
             "pagar": "pago", "pagos": "pago", "nequi": "nequi", "tarjeta": "datafono"}


@dataclass
class Fragmento:
    titulo: str
    texto: str


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _tokens(texto: str) -> list[str]:
    salida = []
    for p in re.findall(r"[a-záéíóúñü0-9]+", texto.lower()):
        p = SINONIMOS.get(p, p)
        p = _norm(p)
        if p in STOPWORDS or len(p) < 2:
            continue
        if len(p) > 4 and p.endswith("s"):
            p = p[:-1]  # plural simple
        salida.append(p)
    return salida


@lru_cache
def fragmentos() -> list[Fragmento]:
    texto = CONOCIMIENTO.read_text(encoding="utf-8")
    partes = re.split(r"^## ", texto, flags=re.M)[1:]
    return [Fragmento(p.split("\n", 1)[0].strip(), p.split("\n", 1)[1].strip()) for p in partes]


@lru_cache
def _indice():
    docs = [_tokens(f.titulo + " " + f.titulo + " " + f.texto) for f in fragmentos()]  # el título pesa doble
    df = Counter(t for d in docs for t in set(d))
    promedio = sum(len(d) for d in docs) / len(docs)
    return docs, df, promedio


def buscar(consulta: str, k: int = 3, umbral: float = 1.0) -> list[dict]:
    docs, df, prom = _indice()
    n, k1, b = len(docs), 1.5, 0.75
    q = _tokens(consulta)
    puntajes = []
    for i, d in enumerate(docs):
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / prom))
        puntajes.append((s, i))
    puntajes.sort(reverse=True)
    frs = fragmentos()
    return [
        {"seccion": frs[i].titulo, "contenido": frs[i].texto, "puntaje": round(s, 2)}
        for s, i in puntajes[:k]
        if s >= umbral
    ]
