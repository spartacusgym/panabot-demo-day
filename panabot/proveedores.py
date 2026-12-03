"""Capa de proveedor de modelos: Gemini (Google AI Studio) o Claude (Anthropic).

Se elige con LLM_PROVIDER en .env. El resto del sistema (arnés, cobertura, RAG, herramientas,
roles) no cambia: solo cambia quién lee la foto y quién decide qué herramienta usar.

Cada proveedor implementa tres operaciones:
- json_con_imagen: foto -> JSON que cumple un esquema (extracción del formato).
- json_texto: texto -> JSON que cumple un esquema (juez de la evaluación).
- agente: bucle de tool use (razonar, actuar, observar) con herramientas propias.
"""

from __future__ import annotations

import json
import os
from typing import Callable

from .config import ajustes

Ejecutor = Callable[[str, dict], dict]


# ---------------------------------------------------------------------------
# Gemini (google-genai)
# ---------------------------------------------------------------------------

class Gemini:
    nombre = "gemini"

    def __init__(self) -> None:
        from google import genai
        from google.genai import types

        clave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        # Sin reintentos internos del SDK (hacen esperar minutos): la cadena de modelos de _generar
        # cambia rápido a otro modelo si uno está saturado. Tiempo máximo por llamada: 45 s.
        self.cliente = genai.Client(api_key=clave, http_options=types.HttpOptions(
            timeout=45_000, retry_options=types.HttpRetryOptions(attempts=1)))
        self.ultimo_modelo = None

    # Modelo de emergencia, rápido y con alta disponibilidad, si el elegido está saturado (503/429).
    EMERGENCIA = "gemini-3.5-flash-lite"
    ALTERNOS = ("gemini-3.6-flash", "gemini-3.1-flash-lite")

    def _generar(self, modelo: str, contents, config):
        """generate_content con resiliencia: reintenta y, si el modelo está saturado, pasa al siguiente."""
        import time

        from google.genai import errors

        cadena = list(dict.fromkeys([modelo, self.EMERGENCIA, *self.ALTERNOS, ajustes().modelo_respaldo]))
        ultimo_error = None
        for m in cadena:
            for _ in range(2):
                try:
                    resp = self.cliente.models.generate_content(model=m, contents=contents, config=config)
                    self.ultimo_modelo = m
                    return resp
                except errors.APIError as e:
                    if getattr(e, "code", None) not in (429, 500, 503, 504):
                        raise
                    ultimo_error = e
                    time.sleep(0.5)
        raise ultimo_error

    @staticmethod
    def _config(**kw):
        from google.genai import types

        return types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="low"), **kw)

    def json_con_imagen(self, modelo: str, imagen: bytes, mime: str, sistema: str, instruccion: str, esquema: dict) -> dict:
        from google.genai import types

        resp = self._generar(
            modelo,
            [types.Part.from_bytes(data=imagen, mime_type=mime), instruccion],
            self._config(system_instruction=sistema, response_mime_type="application/json", response_json_schema=esquema),
        )
        uso = resp.usage_metadata
        datos = json.loads(resp.text)
        datos["_tokens"] = {"entrada": getattr(uso, "prompt_token_count", None), "salida": getattr(uso, "candidates_token_count", None)}
        datos["_modelo_usado"] = self.ultimo_modelo
        return datos

    def json_texto(self, modelo: str, sistema: str, texto: str, esquema: dict) -> dict:
        resp = self._generar(
            modelo, texto,
            self._config(system_instruction=sistema, response_mime_type="application/json", response_json_schema=esquema),
        )
        return json.loads(resp.text)

    def agente(self, modelo: str, sistema: str, historial: list[dict], contexto: str, texto: str,
               herramientas: list[dict], ejecutar: Ejecutor, max_iter: int = 6) -> tuple[str, list[dict]]:
        from google.genai import types

        declaraciones = [types.FunctionDeclaration(name=h["name"], description=h["description"],
                                                   parameters_json_schema=h["input_schema"]) for h in herramientas]
        extra = {"tools": [types.Tool(function_declarations=declaraciones)],
                 "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True)} if declaraciones else {}
        config = self._config(system_instruction=sistema, **extra)
        contenidos = [types.Content(role="user" if m["role"] == "user" else "model", parts=[types.Part(text=m["content"])])
                      for m in historial]
        contenidos.append(types.Content(role="user", parts=[types.Part(text=contexto), types.Part(text=texto)]))
        usadas: list[dict] = []
        resp = None
        for _ in range(max_iter):
            resp = self._generar(modelo, contenidos, config)
            llamadas = resp.function_calls or []
            if not llamadas:
                break
            contenidos.append(resp.candidates[0].content)  # conserva las firmas de pensamiento del modelo
            partes = []
            for c in llamadas:
                salida = ejecutar(c.name, dict(c.args or {}))
                usadas.append({"nombre": c.name, "entrada": dict(c.args or {}), "salida": salida})
                partes.append(types.Part.from_function_response(name=c.name, response={"resultado": json.loads(json.dumps(salida, default=str))}))
            contenidos.append(types.Content(role="user", parts=partes))
        texto_final = ""
        if resp is not None and resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
            texto_final = "".join(p.text for p in resp.candidates[0].content.parts if getattr(p, "text", None) and not getattr(p, "thought", False))
        return texto_final.strip(), usadas


# ---------------------------------------------------------------------------
# Claude (anthropic)
# ---------------------------------------------------------------------------

class Claude:
    nombre = "anthropic"

    def __init__(self) -> None:
        import anthropic

        # Se fija la URL oficial para no heredar un ANTHROPIC_BASE_URL de otra herramienta.
        self.cliente = anthropic.Anthropic(base_url=os.getenv("PANABOT_BASE_URL", "https://api.anthropic.com"),
                                           api_key=os.getenv("ANTHROPIC_API_KEY") or None, max_retries=3, timeout=60)

    def _texto(self, resp) -> str:
        return "\n".join(b.text for b in resp.content if b.type == "text").strip()

    def json_con_imagen(self, modelo, imagen, mime, sistema, instruccion, esquema):
        import base64

        resp = self.cliente.messages.create(
            model=modelo, max_tokens=4000, system=sistema,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": esquema}},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.standard_b64encode(imagen).decode()}},
                {"type": "text", "text": instruccion}]}],
        )
        if resp.stop_reason == "refusal":
            return {"legible": False, "confianza": "baja", "error": "refusal"}
        datos = json.loads(self._texto(resp))
        datos["_tokens"] = {"entrada": resp.usage.input_tokens, "salida": resp.usage.output_tokens}
        return datos

    def json_texto(self, modelo, sistema, texto, esquema):
        resp = self.cliente.messages.create(
            model=modelo, max_tokens=2000, system=sistema,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": esquema}},
            messages=[{"role": "user", "content": texto}],
        )
        return json.loads(self._texto(resp))

    def agente(self, modelo, sistema, historial, contexto, texto, herramientas, ejecutar, max_iter=6):
        mensajes = list(historial) + [{"role": "user", "content": [{"type": "text", "text": contexto}, {"type": "text", "text": texto}]}]
        usadas: list[dict] = []
        resp = None
        for _ in range(max_iter):
            resp = self.cliente.messages.create(
                model=modelo, max_tokens=4000,
                system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                output_config={"effort": "low"}, messages=mensajes,
                **({"tools": herramientas} if herramientas else {}),
            )
            if resp.stop_reason == "refusal":
                return "No puedo ayudar con eso. Puedo ayudarte con turnos, ventas, precios y recetas de la panadería.", usadas
            bloques = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not bloques:
                break
            mensajes.append({"role": "assistant", "content": resp.content})
            resultados = []
            for b in bloques:
                salida = ejecutar(b.name, b.input)
                usadas.append({"nombre": b.name, "entrada": b.input, "salida": salida})
                resultados.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(salida, ensure_ascii=False, default=str)})
            mensajes.append({"role": "user", "content": resultados})
        return (self._texto(resp) if resp else ""), usadas


_instancia = None


def proveedor():
    global _instancia
    nombre = ajustes().proveedor
    if _instancia is None or _instancia.nombre != nombre:
        _instancia = Gemini() if nombre == "gemini" else Claude()
    return _instancia
