"""Las cuatro herramientas del agente y el control de acceso por rol.

El control de acceso es estructural: a un empleado ni siquiera se le ofrecen las herramientas de
finanzas, así que el modelo no puede usarlas aunque lo intenten engañar con el prompt.
"""

from __future__ import annotations

from . import almacen, arnes, cobertura, rag
from .config import hoy

DEF_REGISTRAR = {
    "name": "registrar_turno",
    "description": (
        "Registra la entrega de un turno en la hoja de turnos. Antes de guardar, un arnés valida el esquema, "
        "que ventas_total = efectivo + otros_medios, el rango habitual y que no esté duplicado. Si la validación "
        "falla NO se guarda y devuelve los problemas. Úsala solo con cifras que el usuario escribió explícitamente."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "fecha": {"type": "string", "description": "Fecha del turno en formato AAAA-MM-DD"},
            "turno": {"type": "string", "enum": ["manana", "tarde"]},
            "ventas_total": {"type": "integer", "description": "Ventas totales del turno en pesos"},
            "efectivo": {"type": "integer", "description": "Efectivo en caja sin la base, en pesos"},
            "otros_medios": {"type": "integer", "description": "Datáfono más Nequi, en pesos"},
            "gastos": {"type": "integer", "description": "Gastos pagados en caja durante el turno, en pesos (0 si no hubo)"},
            "notas": {"type": "string", "description": "Observaciones, o cadena vacía"},
        },
        "required": ["fecha", "turno", "ventas_total", "efectivo", "otros_medios", "gastos", "notas"],
        "additionalProperties": False,
    },
}

DEF_CONSULTAR = {
    "name": "consultar_ventas",
    "description": (
        "Devuelve las ventas de un periodo: total, promedio diario, mejor y peor día, días bajo la meta y el "
        "detalle por día. Para un solo día usa la misma fecha en inicio y fin."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "fecha_inicio": {"type": "string", "description": "AAAA-MM-DD"},
            "fecha_fin": {"type": "string", "description": "AAAA-MM-DD"},
        },
        "required": ["fecha_inicio", "fecha_fin"],
        "additionalProperties": False,
    },
}

DEF_COBERTURA = {
    "name": "calcular_cobertura",
    "description": (
        "Calcula para una fecha la meta de venta que cubre los gastos (gastos fijos diarios más gastos variables "
        "del día, dividido por el margen bruto), las ventas acumuladas y cuánto falta por vender."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"fecha": {"type": "string", "description": "AAAA-MM-DD"}},
        "required": ["fecha"],
        "additionalProperties": False,
    },
}

DEF_BUSCAR = {
    "name": "buscar_conocimiento",
    "description": (
        "Busca en la base de conocimiento interna de la panadería (precios, combos, receta de buñuelos, procesos "
        "de apertura, cierre de turno y limpieza). Devuelve las secciones más relevantes o una lista vacía."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"consulta": {"type": "string", "description": "Pregunta o palabras clave"}},
        "required": ["consulta"],
        "additionalProperties": False,
    },
}

HERRAMIENTAS_POR_ROL = {
    "dueno": [DEF_REGISTRAR, DEF_CONSULTAR, DEF_COBERTURA, DEF_BUSCAR],
    "empleado": [DEF_REGISTRAR, DEF_BUSCAR],
}


def registrar_turno(datos: dict, chat_id: str, origen: str = "texto", confirmado: bool = False) -> dict:
    """Valida con el arnés y guarda solo si pasa (o si el humano confirmó problemas confirmables)."""
    r = arnes.validar(datos)
    if r.valido or (confirmado and not r.bloqueantes):
        fila = {**r.datos, "origen": origen + ("_confirmado" if confirmado and not r.valido else "")}
        if confirmado and r.confirmables:
            fila["notas"] = (fila.get("notas") or "") + " | Confirmado con advertencias: " + " ".join(r.confirmables)
        almacen.guardar_turno(fila)
        almacen.fijar_pendiente(chat_id, None)
        almacen.bitacora("turno_guardado", chat_id=chat_id, fila=fila)
        return {"guardado": True, "turno": fila, "cobertura": cobertura.calcular_cobertura(fila["fecha"])}
    if not r.bloqueantes:
        almacen.fijar_pendiente(chat_id, {**r.datos, "origen": origen, "problemas": r.confirmables})
    almacen.bitacora("turno_rechazado", chat_id=chat_id, datos=r.datos, problemas=r.problemas)
    return {
        "guardado": False,
        "problemas": r.problemas,
        "puede_confirmar": not r.bloqueantes,
        "indicacion": (
            "El usuario puede responder SÍ para guardarlo de todas formas o enviar la corrección."
            if not r.bloqueantes
            else "Hay datos faltantes o inválidos: pide la corrección o que reenvíe la foto."
        ),
    }


def ejecutar(nombre: str, entrada: dict, rol: str, chat_id: str) -> dict:
    permitidas = {h["name"] for h in HERRAMIENTAS_POR_ROL[rol]}
    if nombre not in permitidas:  # defensa en profundidad
        almacen.bitacora("herramienta_denegada", chat_id=chat_id, herramienta=nombre, rol=rol)
        return {"error": "Herramienta no permitida para este rol."}
    if nombre == "registrar_turno":
        return registrar_turno(entrada, chat_id, origen="texto")
    if nombre == "consultar_ventas":
        return cobertura.consultar_ventas(entrada["fecha_inicio"], entrada["fecha_fin"])
    if nombre == "calcular_cobertura":
        return cobertura.calcular_cobertura(entrada.get("fecha") or hoy().isoformat())
    if nombre == "buscar_conocimiento":
        resultados = rag.buscar(entrada["consulta"])
        return {"resultados": resultados} if resultados else {"resultados": [], "nota": "No hay información sobre eso en la base de conocimiento."}
    return {"error": f"Herramienta desconocida: {nombre}"}
