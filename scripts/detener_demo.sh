#!/usr/bin/env bash
# Detiene N8N, el túnel y la API de PanaBot.
cd "$(dirname "$0")/.."
docker compose -f docker-compose.n8n.yml down
[ -f datos/.api.pid ] && kill "$(cat datos/.api.pid)" 2>/dev/null && rm -f datos/.api.pid
echo "Demo detenida."
