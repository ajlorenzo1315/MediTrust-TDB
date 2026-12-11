#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "${1:-}" == '--yes-delete-demo-data' ]] || { echo 'Esto elimina TODOS los volúmenes del proyecto (cadena, claves, documentos). Ejecuta: bash scripts/reset.sh --yes-delete-demo-data'; exit 1; }
docker compose -p meditrust-consortium down --volumes --remove-orphans
