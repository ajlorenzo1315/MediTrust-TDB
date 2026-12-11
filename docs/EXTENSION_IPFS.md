# MediTrust — Extensión de almacenamiento y trazabilidad

## Objetivo y alcance

Se conserva la versión validada de los cuatro contratos Solidity. La extensión mejora el almacenamiento IPFS y la consulta de evidencia farmacéutica sin modificar el esquema de datos existente ni generar nuevas transacciones para reparar una réplica. Se corrigen también los archivos frontend y proxy que faltaban en el RAR de referencia. Se mantienen los cinco servicios sanitarios, sus roles, los tratamientos y las citas.

## IPFS: operaciones y reglas

| Operación | Resultado |
|---|---|
| Publicación | Cifra una vez; replica el mismo sobre en dos nodos; exige igualdad de CID. |
| Lectura | Valida SHA-256 del sobre, prueba el nodo alternativo si falla el primero y descifra con AES-GCM. |
| Verificación | Informa por nodo de lectura íntegra, tamaño y pin recursivo; `null` significa pin no comprobable. |
| Reparación | Solo titular del historial; recupera bytes íntegros, vuelve a publicar/pinear y verifica CID y digest. No modifica el contrato. |
| Exportación | Descarga del sobre cifrado; no contiene las claves necesarias para descifrarlo. |

El historial conserva las entradas disponibles y marca las que no puede recuperar o autenticar. Las comprobaciones de seguridad farmacológica y tratamientos rechazan un historial incompleto. El CID no es una credencial. La API sigue verificando la autorización; los nodos Kubo no se exponen directamente al host. Un `cat` correcto no prueba residencia local si el nodo obtiene contenido de otro peer. El pin recursivo complementa la comprobación, y detener un nodo comprueba recuperación efectiva en el otro. Si ambas copias están perdidas, la reparación falla. La pérdida de `master.key` o `index.enc` también puede impedir recuperación: realizar copias protegidas de esos archivos, nunca publicarlos. El cifrado sigue siendo custodiado por el backend, no E2E.

## Cambios de código

- `src/ipfs.mjs`: transporte Kubo inyectable y operaciones publish/recover/verify/repair.
- `src/storage.mjs`: conserva exactamente el formato de sobres, índice y claves; delega el transporte.
- `src/server.mjs`: endpoint POST `/replicas/repair` restringido al titular, identificación del cliente Ethereum real y GET `/lot-history` con eventos, bloques y hashes (sin datos del paciente).
- `frontend/app.js`: exportación, reparación y visualización de eventos de lotes; evita mostrar respuestas de documento si cambia la identidad durante la petición.
- `frontend/index.html`, `frontend/style.css`, `proxy/nginx.conf`: restauración de archivos de la aplicación.
- `tests/ipfs-extension.test.mjs`: siete pruebas independientes con transporte simulado.
- `scripts/check_extension.py`: comprobación contra una demo existente; permite detener temporalmente IPFS A y restaurarlo incluso si falla la comprobación.

## Despliegue incremental

Desde el repositorio actual, con la blockchain ejecutándose, aplica el paquete y ejecuta:

```bash
docker compose build clinical
docker compose up -d --no-deps --force-recreate identity clinical pharmacy scheduling alerts
docker compose up -d --no-deps --force-recreate proxy
docker compose exec -T proxy nginx -t
docker compose exec -T clinical node --test tests/ipfs-extension.test.mjs
```

No se debe ejecutar `docker compose down`, `reset.sh` ni recrear `chain`: Hardhat conserva el estado en memoria. Comprueba los logs y `docker compose ps -a`. El script de extensión utiliza identificadores del `scenario.json` de la campaña existente:

```bash
SCENARIO=$(find evidencias -name scenario.json | sort | tail -1)
python3 scripts/check_extension.py --scenario "$SCENARIO"
# Opcional: prueba de fallo controlada, no ejecutar mientras otros usan el portal
python3 scripts/check_extension.py --scenario "$SCENARIO" --failover --repair-pin
```

`--repair-pin` quita temporalmente el pin de A únicamente tras verificar dos copias, solicita la reparación por API y ejecuta `pin add` en un bloque de restauración. No elimina bloques ni ejecuta recolección de basura.

Si el escenario pertenece a otra instancia blockchain o se han revocado los permisos necesarios, las pruebas pueden fallar. No repetir demo indiscriminadamente. Los resultados nuevos se guardan en `evidencias/extension/results.json` (cada ejecución sustituye ese fichero; archivar si interesa conservar ambas).

## Estado de validación

Siete pruebas simuladas nuevas superadas localmente (14/14 junto con las siete pruebas unitarias originales): integridad y pin, caída, corrupción, reparación de copia perdida, repin, pérdida total y fallo parcial de reparación. El despliegue integrado, la prueba de caída de Kubo, los endpoints y las pantallas nuevas están pendientes de ejecución real. Las 73 comprobaciones HTTP de la versión anterior no se atribuyen automáticamente a esta extensión.

## Límites

Identidades de demostración públicas, no autenticación real; red Hardhat de un solo nodo; claves custodiadas por el servicio; no auditoría de seguridad ni validación clínica. Replicar datos cifrados no equivale a descentralizar el índice ni las claves. No se introducen IA, tokens, códigos QR o nuevas librerías de red innecesarias.

## Referencias técnicas

- https://docs.ipfs.tech/reference/kubo/rpc/
- https://docs.ipfs.tech/concepts/persistence/
- https://docs.ipfs.tech/concepts/privacy-and-encryption/
