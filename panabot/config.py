"""Configuración central. Lee variables de entorno (archivo .env) y rutas del proyecto."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env")

DATOS = RAIZ / "datos"
ESTADO = DATOS / "estado"  # datos que cambian en ejecución (no se versionan)
CONOCIMIENTO = RAIZ / "conocimiento" / "base_conocimiento.md"


@dataclass(frozen=True)
class Ajustes:
    modelo: str
    modelo_respaldo: str
    usar_respaldo: bool
    owner_chat_id: str
    fecha_hoy_fija: str  # vacío = fecha real del sistema
    archivo_turnos: Path
    archivo_bitacora: Path
    archivo_pendientes: Path


@lru_cache
def ajustes() -> Ajustes:
    estado = Path(os.getenv("PANABOT_DIR_ESTADO", ESTADO))
    return Ajustes(
        modelo=os.getenv("PANABOT_MODELO", "claude-haiku-5-5"),
        modelo_respaldo=os.getenv("PANABOT_MODELO_RESPALDO", "claude-sonnet-5-5"),
        usar_respaldo=os.getenv("PANABOT_USAR_RESPALDO", "1") == "1",
        owner_chat_id=os.getenv("OWNER_CHAT_ID", "").strip(),
        fecha_hoy_fija=os.getenv("PANABOT_FECHA_HOY", "").strip(),
        archivo_turnos=estado / "turnos.csv",
        archivo_bitacora=estado / "bitacora.jsonl",
        archivo_pendientes=estado / "pendientes.json",
    )


def hoy() -> date:
    fija = ajustes().fecha_hoy_fija
    return date.fromisoformat(fija) if fija else date.today()


@lru_cache
def config_negocio() -> dict:
    return json.loads((DATOS / "config.json").read_text(encoding="utf-8"))


def cliente_anthropic():
    """Cliente de la API de Anthropic.

    Se fija la URL oficial para no heredar por accidente un ANTHROPIC_BASE_URL del entorno
    (por ejemplo, el de otra herramienta). Se puede cambiar con PANABOT_BASE_URL.
    """
    import anthropic

    return anthropic.Anthropic(
        base_url=os.getenv("PANABOT_BASE_URL", "https://api.anthropic.com"),
        api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        max_retries=3,
        timeout=60,
    )
