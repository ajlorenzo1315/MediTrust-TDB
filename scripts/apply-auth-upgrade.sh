#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
[[ -f docker-compose.yml && -f src/server.mjs && -f ethereum-local/contracts/MediTrust.sol ]] || { echo 'Ejecuta desde la raíz de MediTrust-TDB'; exit 1; }
cmp -s ethereum-local/contracts/MediTrust.sol "$source_dir/ethereum-local/contracts/MediTrust.sol" || { echo 'Los contratos difieren; no se aplica automáticamente.'; exit 1; }
[[ "$source_dir" != "$PWD" ]] || { echo 'Extrae el paquete en una carpeta temporal distinta.'; exit 1; }
backup=$(mktemp -d ../meditrust-auth-backup.XXXXXX)
files=(src/auth.mjs src/ipfs.mjs src/storage.mjs src/server.mjs frontend/index.html frontend/app.js frontend/style.css proxy/nginx.conf tests/auth.test.mjs tests/ipfs-extension.test.mjs scripts/setup_auth.py scripts/auth_client.py scripts/check_auth.py scripts/check_extension.py scripts/demo.py scripts/start.sh docs/AUTH_EXPLORER.md docs/auth-test-local.txt README.md)
for file in "${files[@]}" docker-compose.yml .gitignore .dockerignore; do
 if [[ -f "$file" ]]; then mkdir -p "$backup/$(dirname "$file")"; cp -p "$file" "$backup/$file"; fi
done
# Preserve current compose configuration: add a single read-only mount to identity.
python3 - <<'PY'
from pathlib import Path
p=Path('docker-compose.yml');s=p.read_text();old='volumes: [deployment:/shared:ro, identity-data:/data]';new='volumes: [deployment:/shared:ro, identity-data:/data, "./.auth/users.json:/auth/users.json:ro"]'
if new not in s:
    if s.count(old)!=1: raise SystemExit('Compose personalizado: añade manualmente el montaje de identity indicado en docs/AUTH_EXPLORER.md.')
    p.write_text(s.replace(old,new))
for f in ['.gitignore','.dockerignore']:
    p=Path(f);s=p.read_text() if p.exists() else '';p.write_text(s if '.auth/' in s.splitlines() else s+'\n.auth/\n')
PY
for file in "${files[@]}"; do mkdir -p "$(dirname "$file")"; cp "$source_dir/$file" "$file"; done
python3 scripts/setup_auth.py
printf 'Actualización aplicada. Copia de seguridad: %s\n' "$backup"
