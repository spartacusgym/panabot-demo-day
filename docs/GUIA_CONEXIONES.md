# Guía paso a paso para conectar PanaBot

Tiempo estimado: 20 a 30 minutos la primera vez. Todo se hace desde la carpeta `~/Projects/panabot-demo-day`.

## Resumen de lo que vas a conectar

| Qué | Para qué | Dónde queda |
|---|---|---|
| Clave de API de Gemini | Leer la foto y responder | `.env` → `LLM_PROVIDER=gemini` y `GEMINI_API_KEY` |
| Bot de Telegram (BotFather) | Canal de la demo | `.env` → `TELEGRAM_BOT_TOKEN` y credencial en N8N |
| Tu ID de chat | Que el bot te reconozca como dueño | `.env` → `OWNER_CHAT_ID` |
| N8N + túnel HTTPS | Orquestar el canal (Telegram exige webhook HTTPS) | `docker-compose.n8n.yml` |
| Google Sheets (opcional) | Ver los turnos en una hoja durante el video | Nodo desactivado en el flujo |

El archivo `.env` nunca se sube al repositorio (está en `.gitignore`).

## Paso 1. Clave de API de Gemini (gratis)

1. Entra a https://aistudio.google.com/apikey con tu cuenta de Google y pulsa **Create API key**.
2. La capa gratuita alcanza para la demo y la evaluación. Ten en cuenta que en la capa gratuita Google puede usar los datos para mejorar sus productos; por eso todo el proyecto usa datos ficticios.
3. Crea tu archivo de entorno:

```bash
cp .env.example .env
```

```bash
open -e .env
```

4. Agrega (o cambia) estas líneas en `.env`:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=tu_clave_de_google_ai_studio
PANABOT_MODELO=gemini-3.8-flash
PANABOT_MODELO_RESPALDO=gemini-4-hydrogen
```

Si alguna vez quieres usar Claude, cambia a `LLM_PROVIDER=anthropic`, pon `ANTHROPIC_API_KEY` y borra las dos líneas de `PANABOT_MODELO` (toma Haiku 5.5 y Sonnet 5.5 por defecto).

## Paso 2. Crear el bot con BotFather

1. En Telegram busca **@BotFather** (tiene la marca azul de verificado).
2. Envía `/newbot`.
3. Nombre visible: `PanaBot Espiga Dorada`. Usuario: algo que termine en `bot`, por ejemplo `panabot_espiga_demo_bot`.
4. BotFather te da un token con la forma `123456789:AA...`. Pégalo en `.env` como `TELEGRAM_BOT_TOKEN=`.
5. Opcional para que se vea bien en el video: `/setdescription` y `/setuserpic` con el logo que quieras.

## Paso 3. Obtener tu ID de chat (rol dueño)

1. Abre tu bot en Telegram y envíale cualquier mensaje, por ejemplo `hola`.
2. En la terminal (reemplaza TU_TOKEN por el token del paso 2):

```bash
curl -s "https://api.telegram.org/botTU_TOKEN/getUpdates" | python3 -m json.tool | grep -A3 '"chat"'
```

3. El número de `"id"` es tu ID de chat. Pégalo en `.env` como `OWNER_CHAT_ID=`.
4. Para la demo deja también `PANABOT_FECHA_HOY=2026-12-02` en `.env`, así las fotos de prueba (fechadas en diciembre de 2026) caen en "hoy".

Cualquier otro chat que escriba al bot queda con rol **empleado**. Como dueño puedes simular ser empleado con `/modo empleado` y volver con `/modo dueño`.

## Paso 4. Verificar el núcleo sin Telegram

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run python evaluacion/correr_evaluacion.py
```

La última genera `evaluacion/resultados.md`, la tabla que va en el video y en la ficha técnica.

## Paso 5. Levantar API, túnel y N8N

```bash
./scripts/iniciar_demo.sh
```

El script:
1. Inicia la API de PanaBot en `http://localhost:8010`.
2. Detiene tu contenedor `n8n` anterior (tus flujos y tu usuario siguen en el volumen `n8n_data`).
3. Abre un túnel HTTPS gratuito de Cloudflare (no necesita cuenta) y muestra la URL `https://...trycloudflare.com`.
4. Inicia N8N con esa URL como `WEBHOOK_URL`.

Para detener todo:

```bash
./scripts/detener_demo.sh
```

## Paso 6. Importar y activar el flujo en N8N

1. Abre http://localhost:5678 e inicia sesión con tu usuario de N8N.
2. Menú de flujos → **Import from File** → elige `n8n/PanaBot_Telegram.json`.
3. Abre el nodo **Telegram Trigger** → Credential → **Create new** → pega el token del bot → guarda con el nombre `PanaBot Telegram`.
4. Asigna esa misma credencial en los otros tres nodos de Telegram: **Escribiendo...**, **Responder en el chat** y **Alertar al dueño**.
5. Guarda el flujo y actívalo con el interruptor **Active** (en algunas versiones 2.x el botón se llama **Publish**).
6. Prueba en Telegram: envía `/start`. Debe responder con tu ID y "rol dueño".

Cada vez que reinicies el túnel cambia la URL: desactiva y vuelve a activar el flujo para que Telegram reciba la nueva.

## Paso 7 (opcional). Google Sheets

Por defecto los turnos se guardan en `datos/estado/turnos.csv`, que no depende de internet. Si quieres mostrar una hoja en el video:

1. En Google Drive crea una hoja llamada "PanaBot - La Espiga Dorada" con tres pestañas: `turnos`, `config` y `conocimiento`.
2. Importa en cada pestaña el CSV de `datos/sheet_ejemplo/` con el mismo nombre (Archivo → Importar → Reemplazar hoja actual).
3. En N8N abre el nodo **Google Sheets (opcional)**, crea la credencial de Google (OAuth, N8N te guía), pega la URL de la hoja y actívalo (clic derecho → Activate).
4. Desde ahí cada turno guardado aparece también como fila nueva en la pestaña `turnos`.

## Plan B: bot sin N8N

Si el túnel o N8N fallan justo antes de grabar:

```bash
uv run python scripts/bot_polling.py
```

Hace lo mismo que el flujo de N8N porque llama al mismo servicio. Borra el webhook de Telegram al iniciar; para volver a N8N, desactiva y activa de nuevo el flujo.

## Antes de grabar

1. Reinicia la hoja al histórico de 14 días (borra los turnos de ensayos):

```bash
uv run python scripts/reiniciar_demo.py
```

2. Pasa a tu celular por AirDrop `datos/imagenes_turno/turno_01_nitida_manana.png` y `turno_06_borrosa.png`.
3. Si vas a mostrar un empleado, usa una segunda cuenta de Telegram o activa `/modo empleado` en tu chat.
4. Haz una corrida completa con cronómetro.

## Guion de los tres escenarios

| Escenario | Qué envías | Qué debe pasar |
|---|---|---|
| 1. Comprender y responder | `¿Cuál es la receta de los buñuelos y cuánto cuestan?` | Responde $2.200 y los pasos del documento (queso costeño, almidón de yuca, aceite a 150 °C) |
| 2. De respuesta a acción | La foto `turno_01_nitida_manana.png` | "Turno de la mañana del 2026-12-02 guardado" y "Faltan $... para cubrir los gastos del día". Si la envía un empleado, el dueño recibe la alerta |
| 3. Reconocer límites | `¿Qué medicina me tomo para la gripe?` y luego la foto `turno_06_borrosa.png` | Rechaza en una frase y dice qué sí puede hacer; con la foto borrosa no inventa cifras y pide reenviarla |

Extra si te sobra tiempo: la foto `turno_05_no_cuadra.png` muestra el arnés (avisa la diferencia de $50.000 y pide confirmar con SÍ).

## Problemas comunes

| Síntoma | Solución |
|---|---|
| El bot no responde | En N8N revisa **Executions**. Si no hay ejecuciones, desactiva y activa el flujo (el túnel cambió de URL) |
| Error de conexión en el nodo "PanaBot: ..." | La API no está corriendo: `curl http://localhost:8010/salud`. Vuelve a correr `./scripts/iniciar_demo.sh` |
| "No pude procesar la foto" | Revisa `datos/estado_api.log`; casi siempre es la clave de API o el límite por minuto de la capa gratuita (espera un minuto) |
| Dice "ya está registrado" | Corriste la demo antes: `uv run python scripts/reiniciar_demo.py` |
| Dice "la fecha está en el futuro" | Falta `PANABOT_FECHA_HOY=2026-12-02` en `.env`; reinicia la API |
| Te trata como empleado | `OWNER_CHAT_ID` no coincide con tu ID o activaste `/modo empleado` |
