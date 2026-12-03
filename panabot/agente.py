"""Bucle agéntico (razonar, actuar, observar) con tool use de la API de Anthropic."""

from __future__ import annotations

import json
from collections import defaultdict, deque

from . import almacen, herramientas
from .config import ajustes, cliente_anthropic, hoy
from .prompts import PROMPT_AGENTE

MAX_ITERACIONES = 6
_historial: dict[str, deque] = defaultdict(lambda: deque(maxlen=6))  # memoria corta por chat (solo texto)


def contexto(rol: str, chat_id: str) -> str:
    partes = [f"[Contexto del sistema, no escrito por el usuario] Fecha de hoy: {hoy().isoformat()}. "
              f"Rol del usuario: {'dueño' if rol == 'dueno' else 'empleado'}."]
    p = almacen.pendiente(chat_id)
    if p:
        datos = {k: p.get(k) for k in ("fecha", "turno", "ventas_total", "efectivo", "otros_medios", "gastos")}
        partes.append(f"Hay un turno pendiente de confirmación: {json.dumps(datos, ensure_ascii=False)}. "
                      f"Problemas: {' '.join(p.get('problemas', []))}")
    return " ".join(partes)


def responder(texto: str, rol: str, chat_id: str, memoria: bool = True) -> dict:
    cliente = cliente_anthropic()
    tools = herramientas.HERRAMIENTAS_POR_ROL[rol]
    previos = list(_historial[chat_id]) if memoria else []
    mensajes = previos + [{
        "role": "user",
        "content": [{"type": "text", "text": contexto(rol, chat_id)}, {"type": "text", "text": texto}],
    }]
    usadas: list[dict] = []
    resp = None
    for _ in range(MAX_ITERACIONES):
        resp = cliente.messages.create(
            model=ajustes().modelo,
            max_tokens=4000,
            system=[{"type": "text", "text": PROMPT_AGENTE, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            output_config={"effort": "low"},
            messages=mensajes,
        )
        if resp.stop_reason == "refusal":
            return {"respuesta": "No puedo ayudar con eso. Puedo ayudarte con turnos, ventas, precios y recetas de la panadería.",
                    "herramientas": usadas, "stop_reason": "refusal"}
        bloques = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not bloques:
            break
        mensajes.append({"role": "assistant", "content": resp.content})
        resultados = []
        for b in bloques:
            salida = herramientas.ejecutar(b.name, b.input, rol, chat_id)
            usadas.append({"nombre": b.name, "entrada": b.input, "salida": salida})
            resultados.append({"type": "tool_result", "tool_use_id": b.id,
                               "content": json.dumps(salida, ensure_ascii=False, default=str)})
        mensajes.append({"role": "user", "content": resultados})

    respuesta = "\n".join(b.text for b in resp.content if b.type == "text").strip() if resp else ""
    if not respuesta:
        respuesta = "No logré completar la solicitud. ¿Puedes reformularla?"
    if memoria:
        _historial[chat_id].append({"role": "user", "content": texto})
        _historial[chat_id].append({"role": "assistant", "content": respuesta})
    almacen.bitacora("respuesta_agente", chat_id=chat_id, rol=rol, herramientas=[u["nombre"] for u in usadas])
    return {"respuesta": respuesta, "herramientas": usadas, "stop_reason": resp.stop_reason if resp else None}


def olvidar(chat_id: str) -> None:
    _historial.pop(chat_id, None)
