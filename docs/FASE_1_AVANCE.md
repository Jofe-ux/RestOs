# Fase 1 — Avance por bloques

Fecha de inicio: 2026-11-22. Cada bloque se da por completo solo si sus pruebas pasan. Estado de la fase 0: cerrada (CI verde en GitHub, ejecución #2).

## Bloque 1 — Infraestructura transversal (hecho)

Auditoría `audit_log` (clase A), outbox con secuencia por flujo y publicador, idempotencia. Detalle y pruebas en [FASE_0_RESULTADOS.md](FASE_0_RESULTADOS.md) §3 (`tests/test_phase1_infra.py`).

## Bloque 2 — Identidad e inicio de sesión (hecho en backend)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Tablas de plataforma | `identities` (correo `citext`, hash Argon2, estado, contador de fallos, bloqueo temporal) e `identity_memberships` (índice mantenido por trigger). Sin RLS; el rol de aplicación no tiene ningún privilegio sobre ellas |
| Vínculo membresía–identidad | Columna `memberships.identity_id` **sin modelo Django** y no escribible por el rol de aplicación (privilegios por columna). Solo la fijarán funciones `SECURITY DEFINER` de aprovisionamiento e invitaciones |
| Funciones `auth.*` | `get_credentials`, `list_memberships`, `resolve_membership`, `record_login_result` y el trigger `sync_identity_membership`; dueño `restoos_auth` (sin login, sin bypass), `SECURITY DEFINER`, `search_path` fijo, `EXECUTE` solo para el rol de aplicación |
| Endpoints | `GET /auth/csrf/`, `POST /auth/login/`, `POST /auth/select/`, `POST /auth/logout/` |
| Sesión | Sesión nueva (cookie `restoos_sid`) en el login y otra al elegir restaurante: no hay fijación de sesión. `select` y `logout` exigen CSRF |
| Protecciones | Respuesta idéntica para cuenta inexistente, contraseña errónea, cuenta deshabilitada o bloqueada; hash ficticio para igualar tiempos; bloqueo de 15 min tras 5 fallos; límite de 20 intentos por minuto y origen |

**Pruebas** (`tests/test_identity_login.py`, 24): lista solo los restaurantes de la identidad; respuestas uniformes; bloqueo y reinicio; 2FA falla cerrado; Argon2 y longitud mínima; límite por origen; flujo login→selección→uso→cierre; membresía ajena o inexistente da la misma respuesta; el identificador de identidad lo pone el servidor; identidad deshabilitada, membresía suspendida o tenant cerrado no pueden elegir; cambio de sesión; CSRF; privilegios (la aplicación no lee `identities`, la plataforma no ejecuta `auth.*`, `restoos_auth` sin privilegios sobre tablas de tenant, rol sin login ni bypass, funciones endurecidas); la aplicación no puede vincular una identidad a una membresía; el índice sigue a la membresía. **Control negativo**: al conceder a propósito `SELECT` sobre `identities` a la aplicación y sobre `memberships` a `restoos_auth`, dos pruebas fallaron.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-12 | `restoos_owner` es miembro de `restoos_auth`, `restoos_provisioner` y `restoos_maintenance` | Hace falta para `ALTER FUNCTION … OWNER TO` en las migraciones; el script de inicio lo concede |
| D-13 | `restoos_auth` puede leer `tenants(id, trade_name, status)` por columnas | Para el nombre visible del restaurante y excluir tenants cerrados; es una tabla de plataforma, sin datos de negocio |
| D-14 | Búsqueda por `lower(email::text)` con índice único funcional | El `search_path` fijo de las funciones excluye `public` (donde vive `citext`) |
| D-15 | `tenant_display_name` es una copia: no se actualiza si se renombra el restaurante | Pendiente de un trigger en `tenants` cuando exista el flujo de edición |
| D-16 | Desde ahora, toda columna nueva de `memberships` debe concederse explícitamente a `restoos_app` | Los privilegios de INSERT/UPDATE son por columna |

**Límites y pendientes de este bloque**

1. **2FA (TOTP)**: una identidad con `mfa_enabled` no puede iniciar sesión hasta implementar la verificación (falla cerrado). Falta también el cifrado de `mfa_secret_enc`.
2. **Sin alta de identidades por API**: se crean con `services.create_identity` (pruebas y superadministrador). Las invitaciones y el aprovisionamiento (que vinculan `identity_id`) son los siguientes bloques.
3. Recuperación de contraseña, verificación de correo y cambio de contraseña: sin implementar.
4. El login no tiene CSRF (no hay sesión previa); la mitigación es la cookie `SameSite`. Evaluar un token previo al login.
5. Sin retardo artificial: la igualdad de tiempos se apoya en verificar siempre un hash Argon2.
6. La pantalla de login del frontend aún no existe; los endpoints están probados solo por API.
7. Suite con PgBouncer sin repetir para estas pruebas.

## Siguientes bloques (orden propuesto)

3. Planes, módulos y suscripciones (tablas de plataforma, estados y `op_class`).
4. Aprovisionamiento (`provisioning.seed_tenant`, ISO-23..26) y primer administrador vinculado a su identidad.
5. Invitaciones, TOTP y política de PIN (P-26).
6. Pantalla de login y selección de restaurante en el frontend.
