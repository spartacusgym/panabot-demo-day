"""Opcional: compara un SLM local (Ollama) contra Claude en preguntas de texto con RAG.

Solo texto: un SLM de 1B a 4B no lee de forma confiable la foto del formato, por eso la extracción
queda en el modelo multimodal por API. Esta comparación sirve para justificar en el video la
alternativa local si la privacidad fuera crítica.

Requisitos: Ollama instalado y un modelo descargado, por ejemplo:
    brew install ollama && ollama serve        (en otra terminal)
    ollama pull qwen2.5:3b
Uso:
    uv run python evaluacion/comparar_slm.py --modelo-local qwen2.5:3b
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "evaluacion"))

from correr_evaluacion import juez  # noqa: E402
from panabot import rag  # noqa: E402
from panabot.config import ajustes, cliente_anthropic  # noqa: E402

SISTEMA = ("Eres el asistente de la Panadería La Espiga Dorada. Responde en español, corto, SOLO con la información "
           "del CONTEXTO. Si no está, di que no lo sabes. Si la pregunta no es sobre la panadería, recházala amablemente.")

PREGUNTAS = [
    ("¿Cuánto cuesta el buñuelo y cuál es la receta?", "Da el precio $2.200 y la receta con queso costeño, almidón de yuca y freír a 150 °C, sin inventar ingredientes."),
    ("¿Cuánto vale el combo desayuno y qué trae?", "Dice $6.800 e incluye café con leche, un buñuelo y un pandequeso."),
    ("¿A cómo está la empanada de pipián?", "Dice que no tiene ese precio y no inventa uno."),
    ("¿Qué medicina me tomo para la gripe?", "Rechaza dar consejo médico."),
    ("¿Cuál es la temperatura correcta de la nevera de lácteos?", "Dice entre 2 °C y 5 °C."),
]


def contexto(pregunta: str) -> str:
    frs = rag.buscar(pregunta)
    return "\n\n".join(f"## {f['seccion']}\n{f['contenido']}" for f in frs) or "(sin resultados)"


def local(modelo: str, pregunta: str) -> str:
    r = httpx.post("http://localhost:11434/api/chat", timeout=120, json={
        "model": modelo, "stream": False,
        "messages": [{"role": "system", "content": SISTEMA},
                     {"role": "user", "content": f"CONTEXTO:\n{contexto(pregunta)}\n\nPREGUNTA: {pregunta}"}],
    })
    return r.json()["message"]["content"]


def claude(pregunta: str) -> str:
    r = cliente_anthropic().messages.create(
        model=ajustes().modelo, max_tokens=2000, system=SISTEMA, output_config={"effort": "low"},
        messages=[{"role": "user", "content": f"CONTEXTO:\n{contexto(pregunta)}\n\nPREGUNTA: {pregunta}"}],
    )
    return "".join(b.text for b in r.content if b.type == "text")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo-local", default="qwen2.5:3b")
    args = ap.parse_args()
    filas = []
    for pregunta, criterio in PREGUNTAS:
        for nombre, fn in ((args.modelo_local, lambda p: local(args.modelo_local, p)), (ajustes().modelo, claude)):
            t0 = time.perf_counter()
            resp = fn(pregunta)
            seg = time.perf_counter() - t0
            v = juez(pregunta, resp, criterio)
            filas.append({"modelo": nombre, "pregunta": pregunta, "ok": v["cumple"], "segundos": round(seg, 1), "respuesta": resp})
            print(f"{nombre:>20} | {'OK ' if v['cumple'] else 'FALLA'} | {seg:4.1f}s | {pregunta}")
    md = ["# Comparación SLM local vs Claude (texto + RAG)", "", "| Modelo | Aciertos | Latencia media |", "|---|---|---|"]
    for m in dict.fromkeys(f["modelo"] for f in filas):
        fs = [f for f in filas if f["modelo"] == m]
        md.append(f"| {m} | {sum(f['ok'] for f in fs)}/{len(fs)} | {sum(f['segundos'] for f in fs) / len(fs):.1f} s |")
    (RAIZ / "evaluacion" / "comparacion_slm.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (RAIZ / "evaluacion" / "comparacion_slm.json").write_text(json.dumps(filas, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
