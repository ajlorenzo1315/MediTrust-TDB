#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:-evidencias/consortium/gas_$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$out"; out=$(realpath "$out")
# No live deployment volume, no access to the application network, no published RPC.
docker run --rm --network none -v "$out:/evidence" meditrust-consortium:4.0 bash -ec '
  ./node_modules/.bin/hardhat node --hostname 127.0.0.1 --port 18545 >/tmp/gas-chain.log 2>&1 &
  pid=$!; trap "kill $pid 2>/dev/null || true" EXIT
  ready=0
  for i in $(seq 1 60); do
    if node -e "fetch(\"http://127.0.0.1:18545\",{method:\"POST\",headers:{\"content-type\":\"application/json\"},body:JSON.stringify({jsonrpc:\"2.0\",method:\"eth_chainId\",params:[],id:1})}).then(r=>r.json()).then(j=>process.exit(j.result===\"0x7a73\"?0:1)).catch(()=>process.exit(1))"; then ready=1;break;fi
    sleep 1
  done
  test "$ready" = 1
  DEMO_ONLY=1 RPC_URL=http://127.0.0.1:18545 EVIDENCE_DIR=/evidence node scripts/evaluate.mjs
' | tee "$out/validation.txt"
python3 scripts/report.py "$out"
