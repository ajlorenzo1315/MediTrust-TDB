#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidencias
docker compose exec -T clinical sh -c 'node --test tests/*.test.mjs' | tee evidencias/contract-and-unit-tests.txt
port=$(sed -n 's/^PORT=//p' .env 2>/dev/null | tail -1 || true)
python3 scripts/demo.py --url "http://127.0.0.1:${port:-8080}"
docker compose ps -a > evidencias/containers.txt
