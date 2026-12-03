"""Extracción multimodal: foto del formato -> JSON con esquema garantizado (structured outputs).

Se usa el modelo principal (Haiku 5.5) y, si la lectura queda dudosa, se reintenta una vez con el
modelo de respaldo (Sonnet 5.5). Si ambos dudan, el sistema pide reenviar la foto.
"""

from __future__ import annotations

import base64
import io
import json
import time

from PIL import Image, ImageOps

from .config import ajustes, cliente_anthropic
from .prompts import ESQUEMA_EXTRACCION, PROMPT_EXTRACCION

CIFRAS_PRINCIPALES = ("ventas_total", "efectivo", "otros_medios")


def preparar_imagen(datos: bytes, lado_max: int = 1568) -> tuple[str, str]:
    """Corrige orientación EXIF, reduce tamaño y convierte a JPEG (menos tokens y latencia)."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("RGB")
    img.thumbnail((lado_max, lado_max))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode(), "image/jpeg"


def _llamar(modelo: str, b64: str, media_type: str) -> dict:
    cliente = cliente_anthropic()
    resp = cliente.messages.create(
        model=modelo,
        max_tokens=4000,
        system=PROMPT_EXTRACCION,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA_EXTRACCION}},
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": b64}},
                {"type": "text", "text": "Extrae los campos de este formato de entrega de turno."},
            ],
        }],
    )
    if resp.stop_reason == "refusal":
        return {"legible": False, "confianza": "baja", "error": "refusal"}
    texto = next(b.text for b in resp.content if b.type == "text")
    datos = json.loads(texto)
    datos["_modelo"] = modelo
    datos["_tokens"] = {"entrada": resp.usage.input_tokens, "salida": resp.usage.output_tokens}
    return datos


def lectura_dudosa(d: dict) -> bool:
    return (not d.get("legible")) or d.get("confianza") != "alta" or any(d.get(c) is None for c in CIFRAS_PRINCIPALES)


def extraer_turno(imagen: bytes, usar_respaldo: bool | None = None) -> dict:
    a = ajustes()
    usar_respaldo = a.usar_respaldo if usar_respaldo is None else usar_respaldo
    b64, mt = preparar_imagen(imagen)
    t0 = time.perf_counter()
    datos = _llamar(a.modelo, b64, mt)
    datos["_intentos"] = [a.modelo]
    if usar_respaldo and lectura_dudosa(datos) and a.modelo_respaldo != a.modelo:
        respaldo = _llamar(a.modelo_respaldo, b64, mt)
        respaldo["_intentos"] = [a.modelo, a.modelo_respaldo]
        datos = respaldo
    datos["_segundos"] = round(time.perf_counter() - t0, 2)
    return datos
