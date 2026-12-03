"""API HTTP que N8N llama. Ejecutar: uv run uvicorn panabot.api:app --port 8010

Endpoints:
- GET  /salud          -> verificación rápida.
- POST /mensaje        -> form-data: chat_id, texto (opcional), imagen (archivo, opcional).
- POST /reiniciar-demo -> restaura el histórico (solo desde localhost).
"""

from __future__ import annotations

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from . import almacen
from .servicio import manejar_mensaje

app = FastAPI(title="PanaBot", version="0.1.0")


@app.get("/salud")
def salud() -> dict:
    return {"ok": True, "turnos": len(almacen.leer_turnos())}


@app.post("/mensaje")
async def mensaje(chat_id: str = Form(...), texto: str = Form(""), imagen: UploadFile | None = File(None)) -> dict:
    datos = await imagen.read() if imagen is not None else None
    return manejar_mensaje(chat_id, texto=texto, imagen=datos or None)


@app.post("/reiniciar-demo")
def reiniciar(request: Request):
    if request.client and request.client.host not in ("127.0.0.1", "::1", "localhost"):
        return JSONResponse({"error": "solo local"}, status_code=403)
    almacen.reiniciar()
    return {"ok": True}
