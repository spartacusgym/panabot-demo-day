"""Restaura la hoja de turnos al histórico ficticio (útil antes de cada ensayo o grabación).

Uso: uv run python scripts/reiniciar_demo.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from panabot import almacen  # noqa: E402

almacen.reiniciar()
print(f"Hoja de turnos restaurada: {len(almacen.leer_turnos())} turnos históricos, sin pendientes.")
