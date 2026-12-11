#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ROOT=$(pwd -P)
PORT=${PORT:-18545}
[[ "$PORT" =~ ^[0-9]+$ ]] && (( PORT > 1024 && PORT < 65536 )) || { echo 'Invalid port'; exit 2; }
OUT=${EVIDENCE_DIR:-"$ROOT/evidencias/consortium/gas/$(date -u +%Y%m%dT%H%M%SZ)-$$"}
mkdir -p "$OUT"
OUT=$(realpath "$OUT")
[[ -x node_modules/.bin/hardhat ]] || { echo 'Run npm install first'; exit 2; }
# Refuse to reuse a live chain. Use only a newly started local development chain.
python3 - "$PORT" <<'PY'
import socket, sys
with socket.socket() as s:
    s.bind(('127.0.0.1', int(sys.argv[1])))
PY
./node_modules/.bin/hardhat node --hostname 127.0.0.1 --port "$PORT" > "$OUT/chain.txt" 2>&1 &
PID=$!
trap 'kill "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true' EXIT
RPC="http://127.0.0.1:$PORT"
ready=0
for _ in $(seq 1 60); do
    kill -0 "$PID" 2>/dev/null || { echo 'Chain stopped; inspect chain.txt'; exit 1; }
    if curl --max-time 2 -fsS -H 'content-type: application/json' --data '{"jsonrpc":"2.0","method":"eth_chainId","params":[],"id":1}' "$RPC" | grep -q '0x7a73'; then ready=1; break; fi
    sleep 1
done
[[ $ready == 1 ]] || { echo 'Chain not ready'; exit 1; }
DEMO_ONLY=1 RPC_URL="$RPC" EVIDENCE_DIR="$OUT" node scripts/evaluate.mjs 2>&1 | tee "$OUT/validation.txt"
python3 -I "$ROOT/scripts/report.py" "$OUT"
echo "Evidence: $OUT"
