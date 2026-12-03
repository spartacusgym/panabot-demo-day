"""Genera n8n/PanaBot_Telegram.json (flujo importable en N8N 2.x).

Flujo: Telegram Trigger -> "escribiendo..." -> ¿foto? -> API PanaBot (foto o texto)
       -> respuesta al chat -> ¿alerta? -> mensaje al dueño
       -> ¿guardó? -> fila para Sheets -> Google Sheets (nodo desactivado, opcional)
Uso: uv run python scripts/generar_flujo_n8n.py
"""

import json
import uuid
from pathlib import Path

API = "http://host.docker.internal:8010/mensaje"
CHAT = "={{ $('Telegram Trigger').item.json.message.chat.id }}"


def nodo(nombre, tipo, version, pos, params, **extra):
    return {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, nombre)), "name": nombre,
            "type": tipo, "typeVersion": version, "position": pos, **extra}


def si(nombre, pos, expresion):
    return nodo(nombre, "n8n-nodes-base.if", 2.2, pos, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, nombre + "c")), "leftValue": expresion, "rightValue": "",
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and",
        },
        "options": {},
    })


def http(nombre, pos, con_imagen):
    parametros = [{"name": "chat_id", "value": CHAT}]
    if con_imagen:
        parametros.append({"parameterType": "formBinaryData", "name": "imagen", "inputDataFieldName": "data"})
    else:
        parametros.append({"name": "texto", "value": "={{ $('Telegram Trigger').item.json.message.text || '' }}"})
    return nodo(nombre, "n8n-nodes-base.httpRequest", 4.2, pos, {
        "method": "POST", "url": API, "sendBody": True, "contentType": "multipart-form-data",
        "bodyParameters": {"parameters": parametros}, "options": {"timeout": 90000},
    })


def telegram(nombre, pos, chat, texto):
    return nodo(nombre, "n8n-nodes-base.telegram", 1.2, pos, {
        "resource": "message", "operation": "sendMessage", "chatId": chat, "text": texto,
        "additionalFields": {"appendAttribution": False},
    })


nodos = [
    nodo("Telegram Trigger", "n8n-nodes-base.telegramTrigger", 1.2, [0, 300],
         {"updates": ["message"], "additionalFields": {"download": True, "imageSize": "large"}}),
    nodo("Escribiendo...", "n8n-nodes-base.telegram", 1.2, [220, 120],
         {"resource": "message", "operation": "sendChatAction", "chatId": CHAT, "action": "typing"}),
    si("¿Es foto?", [220, 300], "={{ $('Telegram Trigger').item.json.message.photo !== undefined }}"),
    http("PanaBot: foto de turno", [460, 200], con_imagen=True),
    http("PanaBot: mensaje de texto", [460, 400], con_imagen=False),
    telegram("Responder en el chat", [720, 300], CHAT, "={{ $json.respuesta }}"),
    si("¿Alerta para el dueño?", [960, 200], "={{ !!$('Respuesta API').item.json.alerta_dueno }}"),
    telegram("Alertar al dueño", [1200, 200], "={{ $('Respuesta API').item.json.owner_chat_id }}",
             "={{ $('Respuesta API').item.json.alerta_dueno }}"),
    si("¿Guardó un turno?", [960, 420], "={{ !!$('Respuesta API').item.json.guardado }}"),
    nodo("Fila para Sheets", "n8n-nodes-base.code", 2, [1200, 420],
         {"jsCode": "const t = $('Respuesta API').item.json.turno;\nreturn [{ json: t }];"}),
    nodo("Google Sheets (opcional)", "n8n-nodes-base.googleSheets", 4.5, [1440, 420], {
        "operation": "append",
        "documentId": {"__rl": True, "mode": "url", "value": ""},
        "sheetName": {"__rl": True, "mode": "name", "value": "turnos"},
        "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [], "schema": []},
        "options": {},
    }, disabled=True, notes="Opcional: espeja cada turno guardado en Google Sheets. Actívalo tras conectar tu cuenta."),
    nodo("Respuesta API", "n8n-nodes-base.noOp", 1, [600, 300], {}),
]

conexiones = {
    "Telegram Trigger": {"main": [[{"node": "Escribiendo...", "type": "main", "index": 0},
                                   {"node": "¿Es foto?", "type": "main", "index": 0}]]},
    "¿Es foto?": {"main": [[{"node": "PanaBot: foto de turno", "type": "main", "index": 0}],
                           [{"node": "PanaBot: mensaje de texto", "type": "main", "index": 0}]]},
    "PanaBot: foto de turno": {"main": [[{"node": "Respuesta API", "type": "main", "index": 0}]]},
    "PanaBot: mensaje de texto": {"main": [[{"node": "Respuesta API", "type": "main", "index": 0}]]},
    "Respuesta API": {"main": [[{"node": "Responder en el chat", "type": "main", "index": 0}]]},
    "Responder en el chat": {"main": [[{"node": "¿Alerta para el dueño?", "type": "main", "index": 0},
                                       {"node": "¿Guardó un turno?", "type": "main", "index": 0}]]},
    "¿Alerta para el dueño?": {"main": [[{"node": "Alertar al dueño", "type": "main", "index": 0}], []]},
    "¿Guardó un turno?": {"main": [[{"node": "Fila para Sheets", "type": "main", "index": 0}], []]},
    "Fila para Sheets": {"main": [[{"node": "Google Sheets (opcional)", "type": "main", "index": 0}]]},
}

flujo = {
    "id": "PanaBotDemoDay01",
    "name": "PanaBot - Telegram (Demo Day)",
    "nodes": nodos,
    "connections": conexiones,
    "settings": {"executionOrder": "v1"},
    "pinData": {},
    "active": False,
    "meta": {"templateCredsSetupCompleted": False},
}

salida = Path(__file__).resolve().parents[1] / "n8n" / "PanaBot_Telegram.json"
salida.write_text(json.dumps(flujo, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Flujo escrito en {salida}")
