#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
[[ -f docker-compose.yml && -f src/server.mjs && -f ethereum-local/contracts/MediTrust.sol ]] || { echo 'Ejecuta desde la raíz de MediTrust-TDB'; exit 1; }
cmp -s ethereum-local/contracts/MediTrust.sol "$source_dir/ethereum-local/contracts/MediTrust.sol" || { echo 'Contratos originales distintos. No se aplica automáticamente.'; exit 1; }
[[ "$source_dir" != "$PWD" ]] || { echo 'Extrae el ZIP en una carpeta temporal distinta.'; exit 1; }
# Do not replace the live compose definition, project name, env or existing volumes.
backup=$(mktemp -d ../meditrust-professional-backup.XXXXXX)
files=(src/auth.mjs src/ipfs.mjs src/storage.mjs src/server.mjs src/deploy.mjs src/signer.mjs src/calendar.mjs src/network.mjs src/qbft-init.mjs ethereum-local/contracts/CareExchange.sol frontend/index.html frontend/app.js frontend/style.css frontend/calendar.js proxy/nginx.conf tests/auth.test.mjs tests/ipfs-extension.test.mjs tests/calendar-network.test.mjs tests/care-exchange.test.mjs scripts/setup_auth.py scripts/auth_client.py scripts/check_auth.py scripts/check_extension.py scripts/demo.py scripts/demo.sh scripts/start.sh scripts/start_qbft.sh scripts/check_professional.py scripts/check_qbft.py scripts/apply-professional.sh docs/AUTH_EXPLORER.md docs/PROFESSIONAL.md docs/PROFESSIONAL_TESTS.txt README.md docker-compose.qbft.yml)
for file in "${files[@]}" docker-compose.yml .gitignore .dockerignore; do
 if [[ -f "$file" ]]; then mkdir -p "$backup/$(dirname "$file")"; cp -p "$file" "$backup/$file"; fi
done
python3 - <<'PY'
from pathlib import Path
p=Path('docker-compose.yml');s=p.read_text()
if 'build: ./ethereum-local' not in s and 'build:\n      context: ./ethereum-local' not in s:
    raise SystemExit('Compose personalizado o Ganache: verifica primero la migración Hardhat.')
old='volumes: [deployment:/shared:ro, identity-data:/data]';new='volumes: [deployment:/shared:ro, identity-data:/data, "./.auth/users.json:/auth/users.json:ro"]'
if './.auth/users.json:/auth/users.json:ro' not in s:
    if s.count(old)!=1: raise SystemExit('Compose personalizado: añade manualmente montaje de credenciales de identity.')
    p.write_text(s.replace(old,new))
for f in ['.gitignore','.dockerignore']:
    p=Path(f);s=p.read_text() if p.exists() else ''
    for line in ['.auth/','.qbft/']:
        if line not in s.splitlines():s+='\n'+line+'\n'
    p.write_text(s)
PY
for file in "${files[@]}"; do mkdir -p "$(dirname "$file")"; cp "$source_dir/$file" "$file"; done
python3 scripts/setup_auth.py
chmod +x scripts/*.sh
printf 'Actualización aplicada. Copia de seguridad: %s\n' "$backup"
