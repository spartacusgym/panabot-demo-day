"""Plan B: bot de Telegram sin N8N ni túnel (long polling directo a la API de Telegram).

Úsalo si el túnel o N8N fallan durante la grabación. Hace exactamente lo mismo que el flujo de N8N
porque llama al mismo servicio (panabot.servicio.manejar_mensaje).

Requiere TELEGRAM_BOT_TOKEN en .env. Uso: uv run python scripts/bot_polling.py
Nota: Telegram no permite polling con un webhook activo, así que este script lo borra al iniciar.
Para volver a N8N, desactiva y activa de nuevo el flujo (eso registra otra vez el webhook).
"""

import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from panabot.servicio import manejar_mensaje  # noqa: E402

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
if not TOKEN:
    sys.exit("Falta TELEGRAM_BOT_TOKEN en el archivo .env")
API = f"https://api.telegram.org/bot{TOKEN}"
cliente = httpx.Client(timeout=70)


def enviar(chat_id, texto: str) -> None:
    cliente.post(f"{API}/sendMessage", json={"chat_id": chat_id, "text": texto})


def descargar_foto(fotos: list[dict]) -> bytes:
    file_id = fotos[-1]["file_id"]  # la última es la de mayor resolución
    ruta = cliente.get(f"{API}/getFile", params={"file_id": file_id}).json()["result"]["file_path"]
    return cliente.get(f"https://api.telegram.org/file/bot{TOKEN}/{ruta}").content


def main() -> None:
    cliente.post(f"{API}/deleteWebhook")
    print("PanaBot escuchando por polling. Ctrl+C para salir.")
    offset = None
    while True:
        try:
            r = cliente.get(f"{API}/getUpdates", params={"timeout": 50, "offset": offset, "allowed_updates": '["message"]'}).json()
        except httpx.HTTPError as e:
            print("Error de red, reintento:", e)
            time.sleep(3)
            continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            msg = upd.get("message") or {}
            chat_id = msg.get("chat", {}).get("id")
            if not chat_id:
                continue
            cliente.post(f"{API}/sendChatAction", json={"chat_id": chat_id, "action": "typing"})
            if msg.get("photo"):
                salida = manejar_mensaje(chat_id, imagen=descargar_foto(msg["photo"]))
            else:
                salida = manejar_mensaje(chat_id, texto=msg.get("text", ""))
            enviar(chat_id, salida["respuesta"])
            if salida.get("alerta_dueno"):
                enviar(salida["owner_chat_id"], salida["alerta_dueno"])
            print(f"[{chat_id}] {salida['rol']}: {salida['respuesta'][:80]!r}")


if __name__ == "__main__":
    main()
