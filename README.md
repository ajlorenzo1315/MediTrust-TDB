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

Credenciales públicas de laboratorio, no datos reales; no cifrado E2E.
