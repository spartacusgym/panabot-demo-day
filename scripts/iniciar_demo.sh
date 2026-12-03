#!/usr/bin/env bash
# Levanta todo para la demo: API de PanaBot, túnel HTTPS de Cloudflare y N8N.
# Uso: ./scripts/iniciar_demo.sh        (detener: ./scripts/detener_demo.sh)
set -euo pipefail
cd "$(dirname "$0")/.."

echo "1/4 Iniciando la API de PanaBot en http://localhost:8010 ..."
if ! curl -sf http://localhost:8010/salud >/dev/null; then
  nohup uv run uvicorn panabot.api:app --host 0.0.0.0 --port 8010 > datos/estado_api.log 2>&1 &
  echo $! > datos/.api.pid
  for _ in $(seq 1 30); do curl -sf http://localhost:8010/salud >/dev/null && break; sleep 1; done
fi
curl -sf http://localhost:8010/salud && echo

echo "2/4 Deteniendo el contenedor n8n anterior si está corriendo (tus datos quedan en el volumen n8n_data) ..."
docker stop n8n >/dev/null 2>&1 || true

echo "3/4 Abriendo túnel HTTPS gratuito de Cloudflare ..."
docker compose -f docker-compose.n8n.yml up -d tunel >/dev/null
URL=""
for _ in $(seq 1 40); do
  URL=$(docker logs panabot-tunel 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1 || true)
  [ -n "$URL" ] && break
  sleep 1
done
[ -z "$URL" ] && { echo "No se obtuvo la URL del túnel. Revisa: docker logs panabot-tunel"; exit 1; }
echo "   Túnel: $URL"

echo "4/4 Iniciando N8N con WEBHOOK_URL=$URL ..."
N8N_WEBHOOK_URL="$URL/" docker compose -f docker-compose.n8n.yml up -d --force-recreate n8n >/dev/null
for _ in $(seq 1 60); do curl -sf http://localhost:5678/healthz >/dev/null && break; sleep 1; done

cat <<MSG

Listo.
- N8N:        http://localhost:5678
- Webhook:    $URL
- API:        http://localhost:8010/salud

Importante: cada vez que se reinicia el túnel cambia la URL. En N8N desactiva y vuelve a activar
el flujo "PanaBot - Telegram (Demo Day)" para que Telegram reciba la nueva dirección.
MSG
