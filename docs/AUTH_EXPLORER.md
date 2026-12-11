# Extensión: autenticación y explorador verificable

## Cambios y límites

- Las cuentas ficticias dejan de aceptar `demo-*`. `setup_auth.py` crea una contraseña aleatoria por identidad y deriva su verificador mediante scrypt con sal individual. No se monta el fichero de contraseñas en Docker; solo los verificadores se montan en identity.
- Login: POST `/api/identity/login` con username y password; respuesta con token opaco aleatorio de 256 bits y caducidad de una hora. El servidor de identidad mantiene el SHA-256 del token en memoria, no su valor original. Logout revoca el token; reiniciar identity invalida todas las sesiones. El navegador conserva el token en memoria únicamente.
- Los otros servicios consultan `/internal/session` en identity usando el secreto interno de Docker. Nginx bloquea esas rutas desde el exterior. Se comprueba además el rol on-chain y los permisos clínicos originales. Hay límites de intentos por identidad y globales; no son defensa exhaustiva contra DoS.
- `GET /api/clinical/index?patient=ana` devuelve metadatos de registros del paciente autorizado, CID si existe un compromiso coincidente en el índice local, hash, versión, autor, bloque y transacción del evento. No descifra los documentos ni devuelve claves. La presencia de un CID no acredita disponibilidad; usar Verificar IPFS para comprobar cada réplica. El índice distingue versiones anteriores y referencias ausentes.
- La vista usa los mismos endpoints autorizados de documento, verificación, reparación y exportación cifrada. No se ha añadido una consola administrativa de lectura de todos los historiales.
- La autenticación no equivale a firma individual del usuario: las cuentas de Hardhat siguen bajo custodia del backend de laboratorio. No se utiliza JWT ni ERC20 porque no son necesarios para una sesión revocable centralizada. EIP-712, credenciales verificables, cifrado E2E y QBFT son propuestas futuras. Hardhat sigue siendo de un nodo, el proxy escucha en loopback y HTTP no debe emplearse en producción. Las sesiones no cancelan operaciones ya autorizadas que estén en curso.

## Instalación sobre instancia viva

Aplicar el paquete incremental desde la raíz del proyecto; después `python3 scripts/setup_auth.py`. Revisar `.env` y usar un INTERNAL_KEY aleatorio común a los cinco servicios. `docker compose config --quiet`, `docker compose build clinical`, `docker compose up -d --no-deps --force-recreate identity clinical pharmacy scheduling alerts`, `docker compose up -d --no-deps --force-recreate proxy`. No reiniciar chain ni deploy. La actualización invalida tokens antiguos. Abrir http://localhost:8080 y usar un usuario y contraseña de `.auth/passwords.json` (archivo privado, no incluir en evidencias). Las cuentas se generan una sola vez. No publicar `.auth`.

## Pruebas

`docker compose exec -T clinical node --test tests/auth.test.mjs tests/rules.test.mjs tests/ipfs-extension.test.mjs`.
`python3 scripts/check_auth.py` genera `evidencias/auth/results.json` con diez comprobaciones HTTP, sin copiar contraseñas ni tokens y sin modificar la blockchain. Los scripts demo.py y check_extension.py usan el nuevo login. La campaña previa de 73 comprobaciones corresponde a la versión anterior; repetirla sobre una instancia limpia si se necesita una nueva evaluación completa. No se ha ejecutado Docker en el entorno de generación. Las 18 pruebas unitarias locales están registradas en auth-test-local.txt.
