"""Cálculos financieros deterministas. El modelo nunca hace estas cuentas de memoria.

- Gasto fijo diario = gastos fijos mensuales / días de operación.
- Meta de venta del día = (gasto fijo diario + gastos variables del día) / margen bruto.
- Falta por vender = meta - ventas acumuladas del día.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from . import almacen
from .config import config_negocio


def gasto_fijo_diario() -> float:
    cfg = config_negocio()
    return sum(cfg["gastos_fijos_mensuales"].values()) / cfg["dias_operacion_mes"]


def meta_dia(gastos_variables: float) -> float:
    return (gasto_fijo_diario() + gastos_variables) / config_negocio()["margen_bruto"]


def calcular_cobertura(fecha: str) -> dict:
    turnos = [t for t in almacen.leer_turnos() if t["fecha"] == fecha]
    ventas = sum(t["ventas_total"] for t in turnos)
    gastos = sum(t["gastos"] for t in turnos)
    meta = meta_dia(gastos)
    falta = max(0.0, meta - ventas)
    return {
        "fecha": fecha,
        "turnos_registrados": [t["turno"] for t in turnos],
        "ventas_acumuladas": round(ventas),
        "gastos_variables_del_dia": round(gastos),
        "gasto_fijo_diario": round(gasto_fijo_diario()),
        "margen_bruto": config_negocio()["margen_bruto"],
        "meta_de_venta": round(meta),
        "falta_por_vender": round(falta),
        "excedente": round(max(0.0, ventas - meta)),
        "cubierto": ventas >= meta,
        "porcentaje_meta": round(100 * ventas / meta, 1) if meta else None,
    }


def consultar_ventas(fecha_inicio: str, fecha_fin: str) -> dict:
    ini, fin = date.fromisoformat(fecha_inicio), date.fromisoformat(fecha_fin)
    if fin < ini:
        ini, fin = fin, ini
    por_dia: dict[str, dict] = defaultdict(lambda: {"ventas": 0, "gastos": 0, "efectivo": 0, "otros_medios": 0, "turnos": 0})
    for t in almacen.leer_turnos():
        if ini <= date.fromisoformat(t["fecha"]) <= fin:
            d = por_dia[t["fecha"]]
            d["ventas"] += t["ventas_total"]
            d["gastos"] += t["gastos"]
            d["efectivo"] += t["efectivo"]
            d["otros_medios"] += t["otros_medios"]
            d["turnos"] += 1
    if not por_dia:
        return {"fecha_inicio": ini.isoformat(), "fecha_fin": fin.isoformat(), "dias_con_datos": 0,
                "mensaje": "No hay turnos registrados en ese periodo."}
    dias = []
    for f in sorted(por_dia):
        d = por_dia[f]
        meta = meta_dia(d["gastos"])
        dias.append({"fecha": f, **d, "meta": round(meta), "cubrio_meta": d["ventas"] >= meta})
    total = sum(d["ventas"] for d in dias)
    mejor = max(dias, key=lambda d: d["ventas"])
    peor = min(dias, key=lambda d: d["ventas"])
    return {
        "fecha_inicio": ini.isoformat(),
        "fecha_fin": fin.isoformat(),
        "dias_con_datos": len(dias),
        "ventas_totales": total,
        "gastos_variables_totales": sum(d["gastos"] for d in dias),
        "promedio_diario": round(total / len(dias)),
        "mejor_dia": {"fecha": mejor["fecha"], "ventas": mejor["ventas"]},
        "peor_dia": {"fecha": peor["fecha"], "ventas": peor["ventas"]},
        "dias_bajo_meta": [d["fecha"] for d in dias if not d["cubrio_meta"]],
        "detalle_por_dia": dias,
    }
