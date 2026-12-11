#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Instala Docker Desktop o Docker Engine con Compose v2.' >&2; exit 1; }
docker compose version >/dev/null
if [[ ! -f .env ]]; then
  python3 -c 'import secrets; print("PORT=8082\nINTERNAL_KEY="+secrets.token_hex(32))' > .env
  chmod 600 .env
fi
python3 scripts/setup_auth.py
dc=(docker compose -p meditrust-consortium)
if [[ "${WALLET_RPC:-0}" == 1 ]]; then
  if [[ -n $("${dc[@]}" ps -q chain) ]] && ! "${dc[@]}" port chain 8545 >/dev/null 2>&1; then echo 'Refusing to recreate running Hardhat for optional wallet port. Use a fresh lab.'; exit 1; fi
  dc+=(-f docker-compose.yml -f docker-compose.wallet.yml)
fi
"${dc[@]}" up --build -d
# Compose loads .env; use the same configured port without sourcing arbitrary shell code.
port=${PORT:-$(sed -n 's/^PORT=//p' .env | tail -1)}; port=${port:-8082}
for i in $(seq 1 90); do
  if curl -fsS --max-time 4 "http://127.0.0.1:${port}/api/identity/health" >/dev/null; then
    echo "MediTrust disponible: http://127.0.0.1:${port}"
    "${dc[@]}" ps -a
    exit 0
  fi
  sleep 2
done
"${dc[@]}" ps -a
"${dc[@]}" logs --tail=80 deploy chain ipfs-a ipfs-b identity proxy
exit 1
