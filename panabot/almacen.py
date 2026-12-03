"""Almacenamiento local en CSV (alternativa a Google Sheets).

La hoja `turnos.csv` tiene las mismas columnas que la pestaña `turnos` del Sheet de ejemplo,
así que cambiar a Google Sheets solo exige reemplazar este módulo (o espejar la fila desde N8N).
"""

from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime
from pathlib import Path

from .config import DATOS, ajustes

COLUMNAS = ["fecha", "turno", "responsable", "ventas_total", "efectivo", "otros_medios", "gastos", "notas", "origen"]
NUMERICAS = ("ventas_total", "efectivo", "otros_medios", "gastos")


def _archivo() -> Path:
    ruta = ajustes().archivo_turnos
    if not ruta.exists():
        reiniciar()
    return ruta


def reiniciar() -> None:
    """Restaura la hoja de turnos al histórico ficticio de 14 días y borra pendientes."""
    a = ajustes()
    a.archivo_turnos.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(DATOS / "turnos_historico.csv", a.archivo_turnos)
    a.archivo_pendientes.write_text("{}", encoding="utf-8")


def leer_turnos() -> list[dict]:
    with open(_archivo(), newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    for fila in filas:
        for c in NUMERICAS:
            fila[c] = int(float(fila[c] or 0))
    return filas


def existe_turno(fecha: str, turno: str) -> bool:
    return any(f["fecha"] == fecha and f["turno"] == turno for f in leer_turnos())


def guardar_turno(fila: dict) -> None:
    ruta = _archivo()
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=COLUMNAS, extrasaction="ignore").writerow({c: fila.get(c, "") for c in COLUMNAS})


# ---------------------------------------------------------------------------
# Turnos pendientes de confirmación (uno por chat)
# ---------------------------------------------------------------------------

def _leer_pendientes() -> dict:
    ruta = ajustes().archivo_pendientes
    if not ruta.exists():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8") or "{}")


def pendiente(chat_id: str) -> dict | None:
    return _leer_pendientes().get(str(chat_id))


def fijar_pendiente(chat_id: str, datos: dict | None) -> None:
    p = _leer_pendientes()
    if datos is None:
        p.pop(str(chat_id), None)
    else:
        p[str(chat_id)] = datos
    ruta = ajustes().archivo_pendientes
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Bitácora: registro de cada acción (control de seguridad y trazabilidad)
# ---------------------------------------------------------------------------

def bitacora(evento: str, **datos) -> None:
    ruta = ajustes().archivo_bitacora
    ruta.parent.mkdir(parents=True, exist_ok=True)
    registro = {"cuando": datetime.now().isoformat(timespec="seconds"), "evento": evento, **datos}
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False, default=str) + "\n")
