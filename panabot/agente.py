"""Bucle agéntico (razonar, actuar, observar) con tool use. El proveedor (Gemini o Claude) se elige en .env."""

from __future__ import annotations

import json
from collections import defaultdict, deque

from . import almacen, herramientas
from .config import ajustes, hoy
from .prompts import PROMPT_AGENTE
from .proveedores import proveedor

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
    previos = list(_historial[chat_id]) if memoria else []
    respuesta, usadas = proveedor().agente(
        modelo=ajustes().modelo,
        sistema=PROMPT_AGENTE,
        historial=previos,
        contexto=contexto(rol, chat_id),
        texto=texto,
        herramientas=herramientas.HERRAMIENTAS_POR_ROL[rol],
        ejecutar=lambda nombre, entrada: herramientas.ejecutar(nombre, entrada, rol, chat_id),
        max_iter=MAX_ITERACIONES,
    )
    if not respuesta:
        respuesta = "No logré completar la solicitud. ¿Puedes reformularla?"
    if memoria:
        _historial[chat_id].append({"role": "user", "content": texto})
        _historial[chat_id].append({"role": "assistant", "content": respuesta})
    almacen.bitacora("respuesta_agente", chat_id=chat_id, rol=rol, herramientas=[u["nombre"] for u in usadas])
    return {"respuesta": respuesta, "herramientas": usadas}


def olvidar(chat_id: str) -> None:
    _historial.pop(chat_id, None)
