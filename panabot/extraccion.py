"""Extracción multimodal: foto del formato -> JSON con esquema garantizado (structured outputs).

Se usa el modelo principal (por defecto Gemini 3.8 Flash) y, si la lectura queda dudosa, se reintenta
una vez con el modelo de respaldo (Gemini 4 Hydrogen). Si ambos dudan, el sistema pide reenviar la foto.
"""

from __future__ import annotations

import io
import time

from PIL import Image, ImageOps

from .config import ajustes
from .proveedores import proveedor
from .prompts import ESQUEMA_EXTRACCION, PROMPT_EXTRACCION

CIFRAS_PRINCIPALES = ("ventas_total", "efectivo", "otros_medios")


def preparar_imagen(datos: bytes, lado_max: int = 1568) -> tuple[bytes, str]:
    """Corrige orientación EXIF, reduce tamaño y convierte a JPEG (menos tokens y latencia)."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("RGB")
    img.thumbnail((lado_max, lado_max))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue(), "image/jpeg"


def _llamar(modelo: str, imagen: bytes, media_type: str) -> dict:
    datos = proveedor().json_con_imagen(modelo, imagen, media_type, PROMPT_EXTRACCION,
                                        "Extrae los campos de este formato de entrega de turno.", ESQUEMA_EXTRACCION)
    datos["_modelo"] = modelo
    return datos


def lectura_dudosa(d: dict) -> bool:
    return (not d.get("legible")) or d.get("confianza") != "alta" or any(d.get(c) is None for c in CIFRAS_PRINCIPALES)


def extraer_turno(imagen: bytes, usar_respaldo: bool | None = None) -> dict:
    a = ajustes()
    usar_respaldo = a.usar_respaldo if usar_respaldo is None else usar_respaldo
    img, mt = preparar_imagen(imagen)
    t0 = time.perf_counter()
    datos = _llamar(a.modelo, img, mt)
    datos["_intentos"] = [a.modelo]
    if usar_respaldo and lectura_dudosa(datos) and a.modelo_respaldo != a.modelo:
        respaldo = _llamar(a.modelo_respaldo, img, mt)
        respaldo["_intentos"] = [a.modelo, a.modelo_respaldo]
        datos = respaldo
    datos["_segundos"] = round(time.perf_counter() - t0, 2)
    return datos
