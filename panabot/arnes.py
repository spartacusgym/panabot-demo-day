"""Arnés de validación determinista (módulo 3 del curso).

El modelo propone cifras; este código decide si se pueden guardar. Reglas:
1. Esquema: campos obligatorios, tipos y rangos básicos.
2. Cuadre: ventas_total = efectivo + otros_medios (con tolerancia).
3. Rango razonable según el histórico del mismo turno.
4. Sin duplicados (misma fecha y turno) y fecha no futura.
Si algo falla, el turno NO se guarda: se pide confirmación o reenvío.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from . import almacen
from .config import config_negocio, hoy
from .formato import pesos

CAMPOS_CIFRAS = ("ventas_total", "efectivo", "otros_medios", "gastos")


@dataclass
class Resultado:
    valido: bool
    # Problemas que impiden guardar incluso con confirmación (faltan datos, duplicado...)
    bloqueantes: list[str] = field(default_factory=list)
    # Problemas que el humano puede aceptar explícitamente (no cuadra, fuera de rango)
    confirmables: list[str] = field(default_factory=list)
    datos: dict = field(default_factory=dict)

    @property
    def problemas(self) -> list[str]:
        return self.bloqueantes + self.confirmables

    @property
    def requiere_reenvio(self) -> bool:
        return bool(self.bloqueantes)


def _normalizar(datos: dict) -> dict:
    d = dict(datos)
    turno = (d.get("turno") or "").strip().lower().replace("ñ", "n")
    d["turno"] = turno if turno in ("manana", "tarde") else None
    for c in CAMPOS_CIFRAS:
        v = d.get(c)
        if isinstance(v, str):
            v = v.replace("$", "").replace(".", "").replace(",", "").strip()
            v = int(v) if v.isdigit() else None
        d[c] = int(v) if isinstance(v, (int, float)) else None
    return d


def _rango_historico(turno: str) -> tuple[int, int] | None:
    ventas = [f["ventas_total"] for f in almacen.leer_turnos() if f["turno"] == turno and f.get("origen") == "historico"]
    if len(ventas) < 3:
        return None
    return int(min(ventas) * 0.35), int(max(ventas) * 2.0)


def validar(datos: dict, permitir_duplicado: bool = False) -> Resultado:
    d = _normalizar(datos)
    r = Resultado(valido=False, datos=d)
    cfg = config_negocio()

    # 1. Esquema
    try:
        fecha = date.fromisoformat(str(d.get("fecha") or ""))
    except ValueError:
        fecha = None
        r.bloqueantes.append("La fecha no se pudo leer.")
    if d["turno"] is None:
        r.bloqueantes.append("El turno (mañana o tarde) no se pudo leer.")
    for c in ("ventas_total", "efectivo", "otros_medios"):
        if d[c] is None:
            r.bloqueantes.append(f"El campo '{c.replace('_', ' ')}' está vacío o ilegible.")
        elif d[c] < 0:
            r.bloqueantes.append(f"El campo '{c.replace('_', ' ')}' no puede ser negativo.")
    if d["gastos"] is None:
        d["gastos"] = 0
        r.confirmables.append("No se leyeron gastos; se registrarían como $0.")

    # 4. Fecha y duplicados
    if fecha:
        if fecha > hoy() + timedelta(days=1):
            r.bloqueantes.append(f"La fecha {fecha.isoformat()} está en el futuro.")
        if d["turno"] and not permitir_duplicado and almacen.existe_turno(fecha.isoformat(), d["turno"]):
            r.bloqueantes.append(f"El turno de la {d['turno'].replace('manana', 'mañana')} del {fecha.isoformat()} ya está registrado.")

    if all(d[c] is not None for c in ("ventas_total", "efectivo", "otros_medios")):
        # 2. Cuadre
        diferencia = d["ventas_total"] - (d["efectivo"] + d["otros_medios"])
        if abs(diferencia) > cfg["tolerancia_cuadre"]:
            r.confirmables.append(
                f"No cuadra: ventas {pesos(d['ventas_total'])} y efectivo + otros medios suman "
                f"{pesos(d['efectivo'] + d['otros_medios'])} (diferencia {pesos(diferencia)})."
            )
        d["diferencia_cuadre"] = diferencia
        # 3. Rango razonable
        rango = _rango_historico(d["turno"]) if d["turno"] else None
        if rango and not (rango[0] <= d["ventas_total"] <= rango[1]):
            r.confirmables.append(
                f"Las ventas ({pesos(d['ventas_total'])}) están fuera del rango habitual del turno "
                f"({pesos(rango[0])} a {pesos(rango[1])}). ¿Hay un cero de más o de menos?"
            )
        if d["gastos"] and d["ventas_total"] and d["gastos"] > 0.5 * d["ventas_total"]:
            r.confirmables.append("Los gastos superan la mitad de las ventas del turno.")

    r.valido = not r.problemas
    return r
