#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Docker no está disponible'; exit 1; }
export LAB_UID="$(id -u)" LAB_GID="$(id -g)" QBFT_PREFIX="${QBFT_PREFIX:-172.30.87}" QBFT_PORT="${QBFT_PORT:-8083}"
if [[ ! -f .env ]]; then (umask 077; python3 -c 'import secrets; print("PORT=8082\nINTERNAL_KEY="+secrets.token_hex(32))' > .env); fi
python3 scripts/setup_auth.py
mkdir -p .qbft-v4; chmod 700 .qbft-v4
DC=(docker compose -p meditrust-consortium-qbft -f docker-compose.qbft.yml)
if [[ "${WALLET_RPC:-0}" == 1 ]]; then export WALLET_RPC_PORT="${WALLET_RPC_PORT:-18548}"; DC+=(-f docker-compose.wallet.yml); fi
"${DC[@]}" config --quiet
if [[ "$QBFT_PORT" == "$(sed -n 's/^PORT=//p' .env | tail -1)" || "$QBFT_PORT" == 8082 ]]; then echo "Usa un puerto QBFT independiente (8083 por defecto)."; exit 1; fi
"${DC[@]}" build deploy
# Create separate validator keys and the shared genesis, only on the first run.
"${DC[@]}" run --rm --no-deps --user "$LAB_UID:$LAB_GID" -e QBFT_PREFIX="$QBFT_PREFIX" -v "$PWD/.qbft-v4:/qbft" --entrypoint node deploy src/qbft-init.mjs
"${DC[@]}" up -d chain node-b node-c node-d
# Deploy waits for a progressing QBFT chain and exits successfully before apps start.
"${DC[@]}" up -d --no-build deploy ipfs-a ipfs-b
"${DC[@]}" logs -f deploy & logpid=$!
trap 'kill "$logpid" 2>/dev/null || true' EXIT
cid=$("${DC[@]}" ps -aq deploy)
[[ -n "$cid" ]] || { echo 'Deploy container not found'; exit 1; }
# docker wait returns the exit code as stdout.
code=$(docker wait "$cid")
[[ "$code" == 0 ]] || { echo 'Despliegue QBFT fallido'; exit 1; }
kill "$logpid" 2>/dev/null || true
"${DC[@]}" up -d --no-build
"${DC[@]}" ps -a
for _ in $(seq 1 90); do
 if curl -fsS --max-time 4 "http://127.0.0.1:$QBFT_PORT/api/identity/health" >/dev/null; then
  echo "MediTrust QBFT: http://127.0.0.1:$QBFT_PORT"; exit 0
 fi
 sleep 2
done
"${DC[@]}" logs --tail=80 deploy identity clinical pharmacy scheduling alerts proxy
exit 1
