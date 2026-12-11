# MediTrust-TDB — Extensión IPFS

Prototipo académico sanitario con datos ficticios. Ethereum/Hardhat, cuatro contratos, cinco servicios Docker, dos nodos IPFS y Nginx.

## Inicio desde cero

```bash
bash scripts/start.sh
```

Portal: http://localhost:8080. Para una instalación nueva ejecutar `bash scripts/validate.sh` una sola vez. No reiniciar Hardhat si se desea conservar el estado.

## Actualización de una instancia existente

Usar el paquete incremental, no copiar volúmenes o cambiar el nombre Compose. Ver [guía de extensión](docs/EXTENSION_IPFS.md).

## Seguridad

Credenciales individuales de laboratorio, no datos reales; no cifrado E2E.

## Autenticación y explorador de registros

El portal ahora requiere usuario y contraseña individual. Ejecuta `python3 scripts/setup_auth.py` antes de iniciar Docker; `scripts/start.sh` lo hace automáticamente. Consulta localmente `.auth/passwords.json` para acceder (por ejemplo, usuario `ana`). No publiques este archivo ni sus verificadores. Los tokens opacos tienen vigencia de una hora y se revocan al cerrar sesión. Los tokens públicos anteriores se rechazan. El explorador permite buscar registros autorizados, consultar sus CID, huellas, versiones, bloques y transacciones y verificar las réplicas IPFS.

Para actualizar sin reiniciar la cadena y ejecutar las nuevas pruebas, consulta [Autenticación y explorador](docs/AUTH_EXPLORER.md).
