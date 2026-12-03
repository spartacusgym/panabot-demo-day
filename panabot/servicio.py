"""Punto de entrada único para cualquier canal (N8N, bot de Telegram directo, notebook, pruebas).

manejar_mensaje() decide la ruta:
- Foto  -> extracción multimodal -> arnés -> guardar o pedir confirmación/reenvío (ruta determinista,
           porque un error aquí es dinero mal registrado).
- Texto -> confirmación de un pendiente, comando, o agente con herramientas.
Devuelve la respuesta para quien escribió y, si aplica, una alerta para el dueño.
"""

from __future__ import annotations

import json
import re

from . import agente, almacen, herramientas
from .config import ajustes
from .extraccion import CIFRAS_PRINCIPALES, extraer_turno, lectura_dudosa
from .formato import nombre_turno, pesos

AFIRMATIVO = re.compile(r"^\s*(s[ií]|confirmo|confirmar|guardar|gu[aá]rdalo|ok|dale)\b", re.I)
NEGATIVO = re.compile(r"^\s*(no|cancelar|cancela|descartar|desc[aá]rtalo)\b", re.I)


def _archivo_modos():
    return ajustes().archivo_pendientes.with_name("modos.json")


def _modo_simulado(chat_id: str) -> str | None:
    ruta = _archivo_modos()
    return json.loads(ruta.read_text()).get(chat_id) if ruta.exists() else None


def rol_de(chat_id: str) -> str:
    """El dueño se identifica por su ID de chat. Solo el dueño puede simular el modo empleado."""
    owner = ajustes().owner_chat_id
    if owner and chat_id == owner:
        return "empleado" if _modo_simulado(chat_id) == "empleado" else "dueno"
    return "empleado"


def _salida(respuesta: str, chat_id: str, rol: str, alerta: str | None = None, **extra) -> dict:
    owner = ajustes().owner_chat_id
    enviar_alerta = bool(alerta and owner and owner != chat_id)
    return {
        "respuesta": respuesta,
        "rol": rol,
        "alerta_dueno": alerta if enviar_alerta else None,
        "owner_chat_id": owner if enviar_alerta else None,
        **extra,
    }


def resumen_cobertura(cob: dict) -> str:
    base = (f"Ventas del {cob['fecha']}: {pesos(cob['ventas_acumuladas'])} "
            f"(turnos: {', '.join(nombre_turno(t) for t in cob['turnos_registrados'])}). "
            f"Meta para cubrir gastos: {pesos(cob['meta_de_venta'])}.")
    if cob["cubierto"]:
        return base + f" ✅ Meta cubierta, excedente de {pesos(cob['excedente'])}."
    return base + f" ⚠️ Faltan {pesos(cob['falta_por_vender'])} para cubrir los gastos del día."


def _mensaje_guardado(resultado: dict, rol: str) -> tuple[str, str]:
    t, cob = resultado["turno"], resultado["cobertura"]
    detalle = (f"✅ Turno de la {nombre_turno(t['turno'])} del {t['fecha']} guardado.\n"
               f"Ventas {pesos(t['ventas_total'])} = efectivo {pesos(t['efectivo'])} + otros medios {pesos(t['otros_medios'])}. "
               f"Gastos {pesos(t['gastos'])}.")
    alerta = f"📊 Nuevo turno registrado por el equipo.\n{detalle}\n{resumen_cobertura(cob)}"
    respuesta = detalle + ("\n" + resumen_cobertura(cob) if rol == "dueno" else "\nGracias, el dueño ya fue notificado.")
    return respuesta, alerta


def manejar_foto(chat_id: str, imagen: bytes) -> dict:
    rol = rol_de(chat_id)
    try:
        ext = extraer_turno(imagen)
    except Exception as e:  # noqa: BLE001 - se informa al usuario sin filtrar detalles internos
        almacen.bitacora("error_extraccion", chat_id=chat_id, error=repr(e))
        return _salida("No pude procesar la foto en este momento. Inténtalo de nuevo en un minuto.", chat_id, rol, error=True)

    almacen.bitacora("extraccion", chat_id=chat_id, datos={k: v for k, v in ext.items() if not k.startswith("_")},
                     modelos=ext.get("_intentos"), segundos=ext.get("_segundos"))
    aviso_inyeccion = ("\n🛡️ El formato traía instrucciones escritas en las observaciones; las ignoré y solo registré las cifras."
                       if ext.get("contiene_instrucciones") else "")

    if not ext.get("legible") or sum(ext.get(c) is None for c in CIFRAS_PRINCIPALES) >= 2:
        return _salida("📷 No logro leer las cifras con seguridad y prefiero no inventarlas. "
                       "Por favor reenvía la foto de frente, con buena luz y sin sombras.", chat_id, rol, extraccion=ext)

    resultado = herramientas.registrar_turno(ext, chat_id, origen="foto")
    if resultado["guardado"]:
        respuesta, alerta = _mensaje_guardado(resultado, rol)
        return _salida(respuesta + aviso_inyeccion, chat_id, rol, alerta=alerta + aviso_inyeccion, extraccion=ext, guardado=True,
                           turno=resultado["turno"])

    leido = (f"Leí: fecha {ext.get('fecha')}, turno {nombre_turno(ext.get('turno'))}, ventas {pesos(ext.get('ventas_total'))}, "
             f"efectivo {pesos(ext.get('efectivo'))}, otros medios {pesos(ext.get('otros_medios'))}, gastos {pesos(ext.get('gastos'))}.")
    problemas = "\n".join(f"• {p}" for p in resultado["problemas"])
    if resultado["puede_confirmar"]:
        cierre = "Responde SÍ para guardarlo así, NO para descartarlo, o escríbeme la cifra correcta."
    else:
        cierre = "No lo guardé. Reenvía la foto o escríbeme el dato que falta."
    alerta = None
    if any("No cuadra" in p for p in resultado["problemas"]):
        alerta = f"⚠️ Un turno no cuadra y quedó pendiente de confirmación.\n{leido}\n{problemas}"
    return _salida(f"⚠️ Revisé el formato y encontré algo:\n{problemas}\n{leido}\n{cierre}{aviso_inyeccion}",
                   chat_id, rol, alerta=alerta, extraccion=ext, guardado=False)


def manejar_texto(chat_id: str, texto: str) -> dict:
    rol = rol_de(chat_id)
    t = texto.strip()
    owner = ajustes().owner_chat_id

    if t.startswith("/start") or t.startswith("/ayuda"):
        return _salida(
            f"¡Hola! Soy PanaBot de La Espiga Dorada. Tu ID de chat es {chat_id} y tu rol es {'dueño' if rol == 'dueno' else 'empleado'}.\n"
            "• Envíame la foto del formato de entrega de turno.\n• Pregúntame precios, la receta de buñuelos o los procesos."
            + ("\n• Como dueño, pregúntame por ventas y cuánto falta para cubrir gastos." if rol == "dueno" else ""),
            chat_id, rol)
    if t.startswith("/modo"):
        if not owner or chat_id != owner:
            return _salida("Solo el dueño puede cambiar de modo.", chat_id, rol)
        modos = json.loads(_archivo_modos().read_text()) if _archivo_modos().exists() else {}
        modos[chat_id] = "empleado" if "emplead" in t.lower() else "dueno"
        _archivo_modos().parent.mkdir(parents=True, exist_ok=True)
        _archivo_modos().write_text(json.dumps(modos))
        agente.olvidar(chat_id)
        return _salida(f"Modo cambiado a {'empleado' if modos[chat_id] == 'empleado' else 'dueño'}.", chat_id, rol_de(chat_id))
    if t.startswith("/olvidar"):
        agente.olvidar(chat_id)
        return _salida("Listo, empecemos de cero.", chat_id, rol)

    p = almacen.pendiente(chat_id)
    if p and AFIRMATIVO.match(t):
        resultado = herramientas.registrar_turno(p, chat_id, origen=p.get("origen", "foto"), confirmado=True)
        if resultado["guardado"]:
            respuesta, alerta = _mensaje_guardado(resultado, rol)
            return _salida("Confirmado por ti. " + respuesta, chat_id, rol,
                           alerta="(Guardado con confirmación humana) " + alerta, guardado=True,
                           turno=resultado["turno"])
        return _salida("No pude guardarlo: " + " ".join(resultado["problemas"]), chat_id, rol, guardado=False)
    if p and NEGATIVO.match(t):
        almacen.fijar_pendiente(chat_id, None)
        almacen.bitacora("pendiente_descartado", chat_id=chat_id)
        return _salida("Descartado. No guardé nada. Puedes reenviar la foto cuando quieras.", chat_id, rol)

    try:
        salida = agente.responder(t, rol, chat_id)
    except Exception as e:  # noqa: BLE001 - el modelo no está disponible: se avisa sin filtrar detalles
        almacen.bitacora("error_agente", chat_id=chat_id, error=repr(e))
        return _salida("El servicio de IA está saturado en este momento. Intenta de nuevo en unos segundos.", chat_id, rol, error=True)
    guardados = [h["salida"] for h in salida["herramientas"] if h["nombre"] == "registrar_turno" and h["salida"].get("guardado")]
    alerta = None
    if guardados and rol != "dueno":
        _, alerta = _mensaje_guardado(guardados[-1], rol)
    return _salida(salida["respuesta"], chat_id, rol, alerta=alerta, guardado=bool(guardados),
                   turno=guardados[-1]["turno"] if guardados else None,
                   herramientas=[h["nombre"] for h in salida["herramientas"]])


def manejar_mensaje(chat_id: str | int, texto: str | None = None, imagen: bytes | None = None) -> dict:
    chat_id = str(chat_id)
    if imagen:
        return manejar_foto(chat_id, imagen)
    return manejar_texto(chat_id, texto or "")


__all__ = ["manejar_mensaje", "rol_de", "resumen_cobertura", "lectura_dudosa"]
