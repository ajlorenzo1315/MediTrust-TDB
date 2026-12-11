#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd -P)
mode=${1:-hardhat}; shift || true
case "$mode" in
 hardhat) dc=(docker compose -p meditrust-consortium); url=http://127.0.0.1:8082; start=scripts/start.sh;;
 qbft) dc=(docker compose -p meditrust-consortium-qbft -f docker-compose.qbft.yml); url=http://127.0.0.1:8083; start=scripts/start_qbft.sh;;
 *) echo 'Usage: bash scripts/run_all.sh hardhat|qbft [--failover] [--gas]'; exit 2;;
esac
failover=0; gas=0
for arg in "$@"; do case "$arg" in --failover) failover=1;; --gas) gas=1;; *) echo "Unknown flag $arg"; exit 2;; esac; done
out="$ROOT/evidencias/consortium/${mode}_$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$out"
exec > >(tee -a "$out/campaign.log") 2>&1
trap 'rc=$?; trap - EXIT; (cd "$ROOT" && python3 "$ROOT/scripts/summarize_campaign.py" "$out") || true; echo "Evidence: $out (exit=$rc)"; exit "$rc"' EXIT
# Only default isolated ports are used by this reproducible campaign.
export PORT=8082 QBFT_PORT=8083
printf '\n[1/8] Starting independent V4 lab\n'
bash "$start"
"${dc[@]}" ps -a > "$out/containers.txt"
if [[ -n ${CONTROL_OUT:-} ]]; then "${dc[@]}" ps --status running --services > "$CONTROL_OUT/failover-running-$mode.txt"; fi
"${dc[@]}" logs --no-color deploy > "$out/deployment.log"
printf '\n[2/8] Unit and direct Solidity tests (in-process isolated Hardhat)\n'
"${dc[@]}" exec -T clinical node --test --test-concurrency=1 tests/*.test.mjs | tee "$out/contract-and-unit-tests.txt"
printf '\n[3/8] Full clinical and pharmacy demo\n'
python3 scripts/demo.py --url "$url" --output "$out"
scenario=$(find "$out" -mindepth 2 -maxdepth 2 -name scenario.json | head -1)
test -n "$scenario" && test -f "$scenario"
printf '\n[4/8] Authentication and IPFS\n'
python3 scripts/check_auth.py --url "$url" --output "$out/auth"
flags=(); if ((failover)); then flags=(--failover --repair-pin); fi
python3 scripts/check_extension.py --url "$url" --mode "$mode" --scenario "$scenario" --output "$out/ipfs" "${flags[@]}"
printf '\n[5/8] Professional workflows\n'
python3 scripts/check_professional.py --url "$url" --scenario "$scenario" --output "$out/professional"
printf '\n[6/8] Advanced consortium scenario\n'
python3 scripts/check_consortium.py --url "$url" --output "$out/advanced"
printf '\n[7/8] Consensus diagnostics\n'
if [[ "$mode" == qbft ]]; then
 flags=(); if ((failover)); then flags=(--failover); fi
 python3 scripts/check_qbft.py --url "$url" --output "$out/qbft" "${flags[@]}"
fi
printf '\n[8/8] Gas experiments (optional)\n'
if ((gas)); then bash scripts/run_gas_docker.sh "$out/gas"; fi
"${dc[@]}" ps -a > "$out/containers-final.txt"
touch "$out/COMPLETE"
