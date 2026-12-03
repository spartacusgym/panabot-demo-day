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


MODELOS_POR_DEFECTO = {
    "gemini": ("gemini-3.5-flash-lite", "gemini-4-hydrogen"),
    "anthropic": ("claude-haiku-5-5", "claude-sonnet-5-5"),
}


@dataclass(frozen=True)
class Ajustes:
    proveedor: str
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
    proveedor = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if proveedor not in MODELOS_POR_DEFECTO:
        raise ValueError(f"LLM_PROVIDER debe ser 'gemini' o 'anthropic', no '{proveedor}'")
    principal, respaldo = MODELOS_POR_DEFECTO[proveedor]
    prefijo = "gemini" if proveedor == "gemini" else "claude"

    def modelo(variable: str, defecto: str) -> str:
        # Si el .env trae un modelo de otro proveedor (p. ej. copiado de .env.example), se usa el de por defecto.
        valor = os.getenv(variable, "").strip()
        return valor if valor.startswith(prefijo) else defecto

    return Ajustes(
        proveedor=proveedor,
        modelo=modelo("PANABOT_MODELO", principal),
        modelo_respaldo=modelo("PANABOT_MODELO_RESPALDO", respaldo),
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
