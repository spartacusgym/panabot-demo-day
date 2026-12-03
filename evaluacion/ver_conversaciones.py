"""Genera evaluacion/conversaciones.md: cada caso con lo que se envió y lo que respondió PanaBot.

Uso: uv run python evaluacion/ver_conversaciones.py [sufijo]   (por ejemplo _flash_lite)
"""

import json
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
suf = sys.argv[1] if len(sys.argv) > 1 else ""
casos = {c["id"]: c for c in json.loads((D / "casos.json").read_text(encoding="utf-8"))}
det = json.loads((D / f"resultados_detalle{suf}.json").read_text(encoding="utf-8"))
out = [f"# Conversaciones de la evaluación{suf}", "", f"Proveedor: {det['meta'].get('proveedor')}. Modelo: {det['meta']['modelo']}. Fecha: {det['meta']['fecha']}.", ""]
for r in det["resultados"]:
    c = casos[r["id"]]
    quien = "Dueño" if c["chat"] == "dueno" else "Empleado"
    enviado = f"📷 foto `{c['imagen']}`" if c["tipo"] == "foto" else c["texto"]
    out += [f"## {r['id']} · {r['descripcion']} · {'✅' if r['ok'] else '❌'}", "",
            f"**{quien} envía:** {enviado}", "", "**PanaBot responde:**", ""]
    out += ["> " + linea for linea in (r.get("respuesta") or "(sin respuesta)").splitlines()]
    if r.get("herramientas"):
        out += ["", f"Herramientas usadas: `{r['herramientas']}`"]
    if r.get("fallos"):
        out += ["", f"Fallo: {r['fallos']}"]
    out += [f"", f"Tiempo: {r['segundos']} s", ""]
(D / f"conversaciones{suf}.md").write_text("\n".join(out), encoding="utf-8")
print(D / f"conversaciones{suf}.md")
