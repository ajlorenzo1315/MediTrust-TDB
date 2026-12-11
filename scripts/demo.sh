cat > scripts/demo.sh <<'EOF'
#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

port=$(sed -n 's/^PORT=//p' .env 2>/dev/null \
    | tail -1 || true)

python3 scripts/demo.py \
    --url "http://127.0.0.1:${port:-8080}" \
    "$@"
EOF

