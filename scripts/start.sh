#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Instala Docker Desktop o Docker Engine con Compose v2.' >&2; exit 1; }
docker compose version >/dev/null
if [[ ! -f .env ]]; then
  python3 -c 'import secrets; print("PORT=8080\nINTERNAL_KEY="+secrets.token_hex(32))' > .env
  chmod 600 .env
fi
docker compose up --build -d
# Compose loads .env; use the same configured port without sourcing arbitrary shell code.
port=$(sed -n 's/^PORT=//p' .env | tail -1); port=${port:-8080}
for i in $(seq 1 90); do
  if curl -fsS --max-time 4 -H 'Authorization: Bearer demo-ana' "http://127.0.0.1:${port}/api/identity/status" >/dev/null; then
    echo "MediTrust disponible: http://127.0.0.1:${port}"
    docker compose ps -a
    exit 0
  fi
  sleep 2
done
docker compose ps -a
docker compose logs --tail=80 deploy chain ipfs-a ipfs-b identity proxy
exit 1
