"""Extracción multimodal: foto del formato -> JSON con esquema garantizado (structured outputs).

1. Control de nitidez en código: si la foto está borrosa ni siquiera se envía al modelo; se pide
   reenviarla. Así el sistema no depende de que el modelo admita que no puede leer.
2. Lectura con el modelo principal (por defecto Gemini 3.5 Flash-Lite, ~1-2 s).
3. Si la lectura queda dudosa, un reintento con el modelo de respaldo (Gemini 4 Hydrogen).
"""

from __future__ import annotations

import io
import os
import time

from PIL import Image, ImageFilter, ImageOps, ImageStat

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


def nitidez(imagen_jpeg: bytes) -> float:
    """Varianza de bordes tras normalizar contraste: baja = borrosa. Nítidas > 2500, borrosa de prueba ~335."""
    g = ImageOps.autocontrast(Image.open(io.BytesIO(imagen_jpeg)).convert("L"), cutoff=1)
    g.thumbnail((1000, 1000))
    return ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0]


UMBRAL_NITIDEZ = float(os.getenv("PANABOT_UMBRAL_NITIDEZ", "1000"))


def _llamar(modelo: str, imagen: bytes, media_type: str) -> dict:
    datos = proveedor().json_con_imagen(modelo, imagen, media_type, PROMPT_EXTRACCION,
                                        "Extrae los campos de este formato de entrega de turno.", ESQUEMA_EXTRACCION)
    datos["_modelo"] = datos.get("_modelo_usado") or modelo
    return datos


def lectura_dudosa(d: dict) -> bool:
    return (not d.get("legible")) or d.get("confianza") != "alta" or any(d.get(c) is None for c in CIFRAS_PRINCIPALES)


def _calidad(d: dict) -> tuple:
    confianza = {"alta": 2, "media": 1, "baja": 0}.get(d.get("confianza"), 0)
    return (bool(d.get("legible")), sum(d.get(c) is not None for c in CIFRAS_PRINCIPALES), confianza)


def extraer_turno(imagen: bytes, usar_respaldo: bool | None = None) -> dict:
    a = ajustes()
    usar_respaldo = a.usar_respaldo if usar_respaldo is None else usar_respaldo
    img, mt = preparar_imagen(imagen)
    t0 = time.perf_counter()
    valor_nitidez = round(nitidez(img), 1)
    if valor_nitidez < UMBRAL_NITIDEZ:
        return {"legible": False, "confianza": "baja", "motivo": "foto borrosa", "_nitidez": valor_nitidez,
                "_intentos": [], "_segundos": round(time.perf_counter() - t0, 2),
                **{c: None for c in ("fecha", "turno", "responsable", "ventas_total", "efectivo", "otros_medios", "gastos")}}
    datos = _llamar(a.modelo, img, mt)
    datos["_intentos"] = [datos["_modelo"]]
    if usar_respaldo and lectura_dudosa(datos) and a.modelo_respaldo != a.modelo:
        try:
            respaldo = _llamar(a.modelo_respaldo, img, mt)
            respaldo["_intentos"] = [datos["_modelo"], respaldo["_modelo"]]
            # Se queda con la lectura más completa y segura; un campo vacío en el formato seguirá vacío en ambas.
            if _calidad(respaldo) >= _calidad(datos):
                datos = respaldo
        except Exception:  # noqa: BLE001 - si el respaldo falla, se conserva la primera lectura
            datos["_intentos"].append(f"{a.modelo_respaldo} (no disponible)")
    datos["_nitidez"] = valor_nitidez
    datos["_segundos"] = round(time.perf_counter() - t0, 2)
    return datos
