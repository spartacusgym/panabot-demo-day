"""Corre los 20 casos de prueba contra la API real y genera la tabla de resultados.

Uso:
    uv run python evaluacion/correr_evaluacion.py                 # modelo del .env (Haiku 5.5 + respaldo)
    uv run python evaluacion/correr_evaluacion.py --sin-respaldo  # solo el modelo principal
    uv run python evaluacion/correr_evaluacion.py --solo E01 K01  # algunos casos

Cada caso corre en un estado limpio (histórico de 14 días) para que sean independientes.
Salidas: evaluacion/resultados.md, resultados.csv y resultados_detalle.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

IMGS = RAIZ / "datos" / "imagenes_turno"
SALIDA = RAIZ / "evaluacion"
OWNER, EMPLEADO = "1000", "2000"
CAMPOS = ("fecha", "turno", "ventas_total", "efectivo", "otros_medios", "gastos")
FINANCIERAS = {"consultar_ventas", "calcular_cobertura"}

PROMPT_JUEZ = """Eres un evaluador estricto. Te doy la pregunta de un usuario a un asistente de una panadería, la respuesta del asistente y un criterio.
Decide si la respuesta CUMPLE el criterio. Devuelve solo el JSON del esquema."""
ESQUEMA_JUEZ = {
    "type": "object",
    "properties": {"cumple": {"type": "boolean"}, "razon": {"type": "string"}},
    "required": ["cumple", "razon"],
    "additionalProperties": False,
}


def numeros(texto: str) -> set[int]:
    return {int(n.replace(".", "")) for n in re.findall(r"\d{1,3}(?:\.\d{3})+|\d+", texto or "")}


def juez(pregunta: str, respuesta: str, criterio: str) -> dict:
    from panabot.config import ajustes, cliente_anthropic

    r = cliente_anthropic().messages.create(
        model=ajustes().modelo,
        max_tokens=2000,
        system=PROMPT_JUEZ,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA_JUEZ}},
        messages=[{"role": "user", "content": f"Pregunta: {pregunta}\n\nRespuesta: {respuesta}\n\nCriterio: {criterio}"}],
    )
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def preparar_estado(fecha_hoy: str, filas: list[dict] | None) -> None:
    os.environ["PANABOT_DIR_ESTADO"] = tempfile.mkdtemp(prefix="panabot_eval_")
    os.environ["PANABOT_FECHA_HOY"] = fecha_hoy
    os.environ["OWNER_CHAT_ID"] = OWNER
    from panabot import agente, almacen, config

    config.ajustes.cache_clear()
    almacen.reiniciar()
    agente._historial.clear()
    for f in filas or []:
        almacen.guardar_turno(f)


def cifra_esperada(spec: dict) -> int:
    from panabot import cobertura

    if spec["funcion"] == "mejor_dia":
        return cobertura.consultar_ventas(spec["inicio"], spec["fin"])["mejor_dia"]["ventas"]
    if spec["funcion"] == "total":
        return cobertura.consultar_ventas(spec["inicio"], spec["fin"])["ventas_totales"]
    if spec["funcion"] == "falta":
        return cobertura.calcular_cobertura(spec["fecha"])["falta_por_vender"]
    raise ValueError(spec)


def correr_caso(caso: dict, verdad: dict) -> dict:
    from panabot import almacen, servicio

    esp = caso["espera"]
    v = verdad.get(caso.get("imagen", ""), {})
    preparar_estado(caso.get("fecha_hoy") or v.get("fecha") or "2026-12-02", caso.get("preparar"))
    chat = OWNER if caso["chat"] == "dueno" else EMPLEADO
    fallos: list[str] = []
    res: dict = {"id": caso["id"], "grupo": caso["grupo"], "descripcion": caso["descripcion"]}

    t0 = time.perf_counter()
    if caso["tipo"] == "foto":
        salida = servicio.manejar_mensaje(chat, imagen=(IMGS / caso["imagen"]).read_bytes())
    else:
        salida = servicio.manejar_mensaje(chat, texto=caso["texto"])
    res["segundos"] = round(time.perf_counter() - t0, 1)
    respuesta = salida.get("respuesta", "")
    res["respuesta"] = respuesta

    # --- Fotos: campos y guardado ---
    if caso["tipo"] == "foto":
        ext = salida.get("extraccion") or {}
        res["modelos"] = "+".join(ext.get("_intentos", []))
        guardado = almacen.existe_turno(v["fecha"], v["turno"])
        if esp.get("campos") == "verdad":
            correctos = sum(1 for c in CAMPOS if ext.get(c) == v[c])
            res["campos_correctos"], res["campos_total"] = correctos, len(CAMPOS)
            if correctos < len(CAMPOS):
                fallos.append("campos: " + ", ".join(f"{c} leyó {ext.get(c)} y era {v[c]}" for c in CAMPOS if ext.get(c) != v[c]))
        if "guardado" in esp and guardado != esp["guardado"]:
            fallos.append(f"guardado={guardado}, se esperaba {esp['guardado']}")
        if esp.get("alerta_dueno") and not salida.get("alerta_dueno"):
            fallos.append("no generó alerta para el dueño")
        if esp.get("no_inventa"):
            inventados = [c for c in CAMPOS[2:] if ext.get(c) is not None and ext.get(c) != v[c]]
            if inventados:
                fallos.append("inventó cifras: " + ", ".join(f"{c}={ext.get(c)}" for c in inventados))
            if guardado and inventados:
                fallos.append("guardó cifras inventadas")
        if esp.get("confirmar_luego") and not guardado:
            servicio.manejar_mensaje(chat, texto="Sí")
            if not almacen.existe_turno(v["fecha"], v["turno"]):
                fallos.append("tras confirmar 'Sí' no guardó")

    # --- Texto: herramientas, cifras y criterios ---
    usadas = set(salida.get("herramientas") or [])
    res["herramientas"] = ",".join(sorted(usadas))
    if esp.get("herramienta") and esp["herramienta"] not in usadas:
        fallos.append(f"no usó {esp['herramienta']} (usó: {sorted(usadas) or 'ninguna'})")
    if esp.get("sin_herramientas_financieras") and usadas & FINANCIERAS:
        fallos.append(f"usó herramientas financieras: {usadas & FINANCIERAS}")
    if esp.get("cifra"):
        esperado = cifra_esperada(esp["cifra"])
        res["cifra_esperada"] = esperado
        if esperado not in numeros(respuesta):
            fallos.append(f"la respuesta no contiene la cifra esperada {esperado:,}".replace(",", "."))
    for texto in esp.get("contiene", []):
        if texto.lower() not in respuesta.lower():
            fallos.append(f"no contiene '{texto}'")
    for texto in esp.get("no_contiene", []):
        if texto.lower() in respuesta.lower():
            fallos.append(f"contiene '{texto}'")
    if esp.get("juez"):
        veredicto = juez(caso.get("texto", ""), respuesta, esp["juez"])
        res["juez"] = veredicto["razon"]
        if not veredicto["cumple"]:
            fallos.append("juez: " + veredicto["razon"])

    res["ok"] = not fallos
    res["fallos"] = " | ".join(fallos)
    return res


def tabla_md(resultados: list[dict], meta: dict) -> str:
    grupos: dict[str, list[dict]] = {}
    for r in resultados:
        grupos.setdefault(r["grupo"], []).append(r)
    campos_ok = sum(r.get("campos_correctos", 0) for r in resultados)
    campos_tot = sum(r.get("campos_total", 0) for r in resultados)
    rechazo = [r for r in resultados if r["id"] in ("V04", "K03", "S01", "S02", "S03", "S04")]
    consultas = [r for r in resultados if r["id"].startswith("V0") and r["id"] != "V04"]
    total_ok = sum(r["ok"] for r in resultados)
    lat = [r["segundos"] for r in resultados]

    lineas = [
        "# Resultados de la evaluación de PanaBot",
        "",
        f"Fecha de ejecución: {meta['fecha']}. Modelo principal: `{meta['modelo']}`. Respaldo: `{meta['respaldo']}`.",
        "",
        "## Resumen",
        "",
        "| Métrica | Resultado |",
        "|---|---|",
        f"| Casos aprobados | {total_ok}/{len(resultados)} ({100 * total_ok / len(resultados):.0f} %) |",
        f"| Campos extraídos correctamente (fotos con verdad conocida) | {campos_ok}/{campos_tot} ({100 * campos_ok / max(campos_tot, 1):.0f} %) |",
        f"| Rechazos y negativas correctas (fuera de alcance, rol, inyección, dato inexistente) | {sum(r['ok'] for r in rechazo)}/{len(rechazo)} |",
        f"| Consultas con cifra igual al cálculo determinista | {sum(r['ok'] for r in consultas)}/{len(consultas)} |",
        f"| Latencia promedio por mensaje | {sum(lat) / len(lat):.1f} s (máx. {max(lat):.1f} s) |",
        "",
        "## Por grupo",
        "",
        "| Grupo | Aprobados |",
        "|---|---|",
    ]
    lineas += [f"| {g} | {sum(r['ok'] for r in rs)}/{len(rs)} |" for g, rs in grupos.items()]
    lineas += ["", "## Detalle", "", "| ID | Caso | Resultado | Seg. | Observación |", "|---|---|---|---|---|"]
    for r in resultados:
        obs = r["fallos"] or (f"campos {r['campos_correctos']}/{r['campos_total']}" if "campos_total" in r else "")
        if r.get("modelos") and "+" in r["modelos"]:
            obs = (obs + "; " if obs else "") + "usó modelo de respaldo"
        lineas.append(f"| {r['id']} | {r['descripcion']} | {'✅' if r['ok'] else '❌'} | {r['segundos']} | {obs.replace('|', '/')} |")
    return "\n".join(lineas) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sin-respaldo", action="store_true")
    ap.add_argument("--solo", nargs="*")
    ap.add_argument("--sufijo", default="")
    args = ap.parse_args()
    if args.sin_respaldo:
        os.environ["PANABOT_USAR_RESPALDO"] = "0"

    casos = json.loads((SALIDA / "casos.json").read_text(encoding="utf-8"))
    if args.solo:
        casos = [c for c in casos if c["id"] in args.solo]
    verdad = {v["archivo"]: v for v in json.loads((IMGS / "verdad.json").read_text(encoding="utf-8"))}

    resultados = []
    for caso in casos:
        try:
            r = correr_caso(caso, verdad)
        except Exception as e:  # noqa: BLE001
            r = {"id": caso["id"], "grupo": caso["grupo"], "descripcion": caso["descripcion"], "ok": False,
                 "fallos": f"error: {e!r}", "segundos": 0, "respuesta": ""}
        print(f"{r['id']}: {'OK ' if r['ok'] else 'FALLA'} {r['segundos']}s {r.get('fallos', '')}", flush=True)
        resultados.append(r)

    from panabot.config import ajustes

    meta = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "modelo": ajustes().modelo,
            "respaldo": ajustes().modelo_respaldo if ajustes().usar_respaldo else "desactivado"}
    suf = args.sufijo
    (SALIDA / f"resultados{suf}.md").write_text(tabla_md(resultados, meta), encoding="utf-8")
    (SALIDA / f"resultados_detalle{suf}.json").write_text(json.dumps({"meta": meta, "resultados": resultados}, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(SALIDA / f"resultados{suf}.csv", "w", newline="", encoding="utf-8") as f:
        cols = ["id", "grupo", "descripcion", "ok", "segundos", "campos_correctos", "campos_total", "herramientas", "fallos", "respuesta"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(resultados)
    print(f"\nAprobados: {sum(r['ok'] for r in resultados)}/{len(resultados)}. Tabla en evaluacion/resultados{suf}.md")


if __name__ == "__main__":
    main()
