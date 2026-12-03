# PanaBot: agente de turnos y ventas para panaderías

Proyecto del Demo Day de la microcredencial **Modelos de Lenguaje e IA Generativa** (Universidad de Caldas).

PanaBot convierte la foto del formato de entrega de turno en cifras validadas, las guarda, le dice al dueño cuánto falta vender para cubrir los gastos del día y responde preguntas del personal sobre precios, recetas y procesos. Todo lo demás lo rechaza.

> **Datos 100 % ficticios.** La "Panadería La Espiga Dorada", sus precios, receta, gastos, histórico e imágenes fueron inventados para la demo. No hay claves de API en el repositorio.

## Arquitectura

```mermaid
flowchart LR
    T[Telegram<br/>foto o texto] --> N[N8N<br/>Telegram Trigger]
    N --> A[API PanaBot<br/>FastAPI]
    A -->|foto| X[Extracción multimodal<br/>Gemini 3.8 Flash + respaldo Gemini 4 Hydrogen]
    X --> H[Arnés de validación<br/>esquema, cuadre, rango, duplicados]
    A -->|texto| G[Agente con herramientas<br/>razonar, actuar, observar]
    G --> H
    G --> R[buscar_conocimiento<br/>RAG BM25 por secciones]
    G --> C[consultar_ventas<br/>calcular_cobertura]
    H -->|válido o confirmado| S[(Hoja de turnos<br/>CSV / Google Sheets)]
    H -->|dudoso| Q[Pide confirmación<br/>o reenvío]
    S --> C
    A --> N --> T
    N -->|alerta| D[Chat del dueño]
```

| Pieza | Dónde | Decisión |
|---|---|---|
| Canal | Telegram + N8N (`n8n/PanaBot_Telegram.json`) | Telegram se configura en minutos; WhatsApp exige la API de Meta y queda como siguiente paso |
| Modelo | Gemini por API: `gemini-3.8-flash`, respaldo `gemini-4-hydrogen` (configurable; también soporta Claude con `LLM_PROVIDER=anthropic`) | Necesita visión para leer la foto, tool calling y salida JSON con esquema, y buen español. Flash es rápido y tiene capa gratuita en Google AI Studio; Hydrogen solo entra si la lectura queda dudosa |
| Prompt | `panabot/prompts.py` | Rol, alcance cerrado, reglas de no inventar, rechazo, contenido de fotos como dato y estilo para Telegram |
| Conocimiento | `conocimiento/base_conocimiento.md` + `panabot/rag.py` | Chunking por sección y BM25. Con 10 fragmentos un índice vectorial no mejora la precisión y agrega un servicio que puede fallar en vivo |
| Herramientas | `panabot/herramientas.py` | `registrar_turno`, `consultar_ventas`, `calcular_cobertura`, `buscar_conocimiento`, con esquemas estrictos |
| Agente | `panabot/agente.py` | Bucle de tool use: el modelo elige la herramienta según el mensaje |
| Arnés | `panabot/arnes.py` | Validación determinista antes de guardar; la confirmación humana es obligatoria ante dudas |
| Cálculos | `panabot/cobertura.py` | Meta y faltante en código, nunca en el modelo |
| Datos | `datos/estado/turnos.csv` (local) o Google Sheets (nodo opcional en N8N) | El CSV hace la demo independiente de la red; el Sheet de ejemplo está en `datos/sheet_ejemplo/` |

**¿Por qué la foto sigue una ruta fija y el texto va al agente?** Un error al leer la foto es dinero mal registrado, así que la foto pasa siempre por extracción, arnés y confirmación, en ese orden. El texto sí es abierto (pregunta de receta, consulta de ventas, turno escrito, algo fuera de alcance) y ahí el agente decide qué herramienta usar.

**¿Por qué Gemini y por qué es configurable?** Cualquier modelo multimodal con tool calling sirve para esta arquitectura, porque las cifras y las reglas viven en código. Gemini Flash se eligió por su capa gratuita y su velocidad; la capa `panabot/proveedores.py` permite cambiar a Claude con una variable, sin tocar el arnés, el RAG ni las herramientas.

**¿Por qué no hay fine-tuning?** Según el árbol de decisión del curso, RAG se usa cuando falta conocimiento y LoRA cuando falta comportamiento. Aquí faltaba conocimiento (precios, receta, cifras del negocio) y el formato de salida se logra con prompt y esquema JSON. Entrenar no resolvería nada que no resuelvan prompt, RAG y herramientas.

## Las cuatro herramientas

| Herramienta | Qué hace | Quién la tiene |
|---|---|---|
| `registrar_turno` | Valida con el arnés y guarda solo si cuadra (o si un humano confirma advertencias) | Dueño y empleados |
| `consultar_ventas` | Total, promedio, mejor y peor día y días bajo la meta de un periodo | Solo dueño |
| `calcular_cobertura` | Meta del día = (gasto fijo diario + gastos variables) / margen; faltante | Solo dueño |
| `buscar_conocimiento` | Recupera las secciones relevantes de la base de conocimiento | Dueño y empleados |

## Seguridad y responsabilidad

| Riesgo | Control |
|---|---|
| Lectura errónea de cifras | Esquema estricto, cuadre `ventas = efectivo + otros medios`, rango según histórico, reintento con modelo de respaldo, confirmación humana |
| Alucinación de datos financieros | Las cifras salen solo de herramientas deterministas; si un campo es ilegible queda `null` y nunca se calcula |
| Inyección de instrucciones (en el chat o escritas en la foto) | El contenido de fotos y herramientas se trata como dato; la extracción marca `contiene_instrucciones`; el agente no puede ampliar sus permisos |
| Empleado accede a finanzas | Roles por ID de chat; al empleado no se le ofrecen las herramientas financieras (control estructural, no solo de prompt) |
| Envío de datos a terceros | Solo se envía al modelo la foto del formato y el texto del chat; no hay datos de clientes. La capa gratuita de Gemini puede usar los datos para mejorar productos: por eso la demo usa solo datos ficticios, y en producción se usaría la capa paga (que no los usa) o un modelo local |
| Trazabilidad | Cada extracción, guardado, rechazo y respuesta queda en `datos/estado/bitacora.jsonl` |

Límites declarados: letra muy ilegible, un solo canal, sin integración contable y no es un sistema de producción. Siguientes pasos: WhatsApp, reportes semanales y modelo local (Ollama) para el texto si la privacidad lo exige.

## Evaluación

20 casos en `evaluacion/casos.json` en cinco grupos: extracción de fotos (6), cuadre de cifras (3), consultas de ventas (4), conocimiento (3), fuera de alcance e inyección (4). Las verificaciones son deterministas (campos contra `verdad.json`, cifras contra el cálculo en código, herramientas usadas) y un juez LLM revisa solo los rechazos y el "no lo sé". Resultados: [`evaluacion/resultados.md`](evaluacion/resultados.md).

## Cómo correrlo

Requisitos: macOS o Linux, [uv](https://docs.astral.sh/uv/), Docker (para N8N) y una clave de API de Gemini (gratis en [Google AI Studio](https://aistudio.google.com/apikey)) o de Anthropic.

```bash
uv sync                                    # instala dependencias (Python 3.12)
cp .env.example .env                       # y completa LLM_PROVIDER=gemini, GEMINI_API_KEY, OWNER_CHAT_ID, TELEGRAM_BOT_TOKEN
uv run pytest                              # 18 pruebas sin API
uv run python evaluacion/correr_evaluacion.py   # 20 casos contra la API
./scripts/iniciar_demo.sh                  # API + túnel + N8N
```

La guía completa para conectar Telegram, N8N y opcionalmente Google Sheets está en [`docs/GUIA_CONEXIONES.md`](docs/GUIA_CONEXIONES.md).

## Estructura

```
panabot/                 núcleo (config, proveedores Gemini/Claude, almacén, arnés, cobertura, RAG, extracción, agente, servicio, API)
conocimiento/            base de conocimiento ficticia (precios, receta, procesos)
datos/                   config.json, histórico de 14 días, imágenes de prueba y Sheet de ejemplo
evaluacion/              casos, ejecutor, resultados y comparación opcional con un SLM local
n8n/                     flujo importable de N8N
notebooks/               recorrido revisable del núcleo
scripts/                 generadores de datos, flujo y notebook; inicio y reinicio de la demo; bot plan B
tests/                   pruebas unitarias sin API
docs/                    guía de conexiones, guion del video y ficha técnica
```
