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
7. Suite con PgBouncer sin repetir para estas pruebas. CI de GitHub pendiente de confirmar para `c4848f0`.

## Bloque 3 — Planes y suscripciones (hecho en backend, con límites)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Tablas de plataforma | `modules` (14, sembrados), `plans`, `plan_prices`, `plan_modules`, `plan_limits`, `tenant_modules`, `tenant_limit_overrides`, `billing_policies` (por defecto: gracia 7 días, avisos 15/7/3/1, modo `restricted`, corte 04:00), `subscriptions` (una vigente por tenant), `subscription_payments`, `payment_reports`, `grace_extensions`, `platform_audit_log`. No se siembran planes ni precios (O-06) |
| Acceso del tenant | Solo las vistas `tenant_subscription_view` y `tenant_modules_view`; el rol de aplicación no tiene privilegios sobre las tablas |
| Estados | Evaluación pura y convergente con corte controlado (RN-SUB-1, 3, 4, 5, 15); tarea Celery `billing.evaluate_subscriptions` programada cada hora |
| Cumplimiento | `SubscriptionMiddleware`: cada vista declara `op_classes`; una escritura sin declarar se trata como `create`; `402 subscription_restricted`, `403 account_suspended`, `403 subscription_cancelled`, `403 module_not_enabled` |
| Servicios del superadministrador | Alta (con o sin prueba), registrar y anular pagos, suspender, reactivar, cancelar, aprobar extensión de gracia, activar y desactivar módulos, cambio de plan con validación de límites. Todos auditan en la misma transacción |
| Límites | `max_branches` se valida al crear una sucursal, con bloqueo consultivo (`409 limit_reached`) |

**Pruebas** (`tests/test_billing.py`): reglas de estado y de decisión; evaluación idempotente; corte controlado; pagos, duplicados, anulación, suspensión, cancelación sin pérdida de datos, extensiones; cumplimiento por API y por estado; módulos y dependencias; límites con 6 altas simultáneas; cambio de plan; aislamiento por vistas; pagos y auditoría inalterables; **SEG-16** (falla si una vista de escritura no declara clase). **Control negativo**: sin el middleware fallan 5 pruebas. Cubre AC-SUB-01, 02 (parte de rechazo), 06, 07, 08 y 11.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-17 | `current_period_end` es el primer día **no** cubierto; la gracia dura desde ese día `grace_days` completos | AC-SUB-01 y 02: «vence hoy» pasa a gracia y a los 7 días se restringe |
| D-18 | `billing_policies.restriction_cutoff_local` (04:00), `subscriptions.base_period_end` y `grace_days`, `grace_extensions.applies_to_period_end` | Campos no listados en MODELO_DATOS, necesarios para RN-SUB-3, 5, 10 y 12 |
| D-19 | Sin suscripción el restaurante se trata como `restricted` y no puede crear sucursales | Falla cerrado; el aprovisionamiento creará siempre la suscripción |
| D-20 | El límite se valida con bloqueo consultivo por (tenant, clave) | El rol de aplicación no puede bloquear filas de plataforma |

**Límites y pendientes de este bloque**

1. **`suspended` y `cancelled` deniegan a todos**: el propietario/administrador y los «pendientes propios» (RN-SUB-11) dependen de roles, cajas y órdenes, que no existen. Los ganchos están y fallan cerrado.
2. **Corte controlado**: aún no hay cajas ni mesas; el gancho de operaciones abiertas responde «ninguna».
3. `allow_close_cash` y `allow_resolve_orders` solo bloquean `settle` cuando ambos son falsos; separarlos exige subclases de operación.
4. **Sin API**: no hay endpoints de superadministrador (falta la autenticación de plataforma) ni funciones puente `billing.report_payment` / `request_grace_extension` para el tenant.
5. Avisos de vencimiento (RN-SUB-2) pendientes del módulo de notificaciones.
6. Docker Compose no tiene servicios `worker` ni `beat`: la tarea horaria está programada pero no se ejecuta sola en local.
7. Los restaurantes de demostración (`seed_demo_tenants`) no tienen suscripción: no pueden crear sucursales.
8. Solo `max_branches` se valida al crear; los demás límites llegan con sus módulos. AC-SUB-03, 04, 05 (terminales), 09 y 10 dependen de módulos futuros.
9. Suite con PgBouncer sin repetir.

## Bloque 4 — Aprovisionamiento e invitación (hecho en backend; sin API de superadministrador)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Tablas de tenant | `roles` (13 base), `membership_branch_roles`, `employee_profiles`, `tenant_settings`, `payment_methods`; en `memberships`: `invited_email`, `invited_at`, `accepted_at` |
| Tablas de plataforma | `provisioning_jobs`, `tenant_seed_log` (solo inserción), `auth_tokens` (solo el hash) |
| `provisioning.seed_tenant` | `SECURITY DEFINER` de `restoos_provisioner`, ejecutable solo por la plataforma; bloqueo consultivo, idempotente, restaura el contexto, audita |
| Alta | Una sola transacción en `platform`: restaurante, límites, suscripción, módulos, siembra, invitación y activación. Idempotente por clave |
| Después del COMMIT | `finish_provisioning` envía la invitación; barrido cada 5 min; tras 8 fallos queda `failed` |
| Invitación | `POST /auth/invitations/accept/` (token y contraseña); crea la identidad o vincula la existente sin cambiar su contraseña |
| Consola | `manage.py provision_tenant` (mientras no exista la API de plataforma) |
| Suscripción suspendida | El propietario y el administrador ya conservan lectura (cierra en parte el límite 1 del bloque 3) |

**Pruebas** (`tests/test_provisioning.py`): ISO-23 a ISO-26; AC-F1, AC-F1b, AC-F1c; punta a punta invitación → login → selección → uso con límite de plan; invitación de un solo uso, vencida o desconocida con respuesta igual; identidad previa y deshabilitada; correo caído; error antes del COMMIT sin residuos; privilegios mínimos de los dos roles. Además, una verificación manual contra el servidor local (comando, correo en consola y llamadas HTTP reales con CSRF) pasó el 2026-11-27.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-21 | La siembra crea la sucursal inicial y `restoos_provisioner` recibe `INSERT` en `branches` | Sin sucursal no se puede asignar el rol Propietario |
| D-22 | Rol nuevo `restoos_invitations` para `auth.accept_invitation` | `restoos_auth` no debe tocar tablas de tenant (ISO-29) y la aplicación no puede escribir `identity_id` |
| D-23 | `seed_tenant` recibe además los datos del administrador y de la sucursal | El aprovisionador no lee la tabla de trabajos |
| D-24 | El token se genera al enviar el correo y `auth_tokens` guarda el destinatario | Solo se almacena el hash; la plataforma no lee tablas de tenant |
| D-25 | Entrega de la invitación «al menos una vez» | Si el proceso muere entre enviar y confirmar, se reenvía un enlace nuevo y el anterior deja de valer |

**Límites y pendientes de este bloque**

1. **Sin autenticación ni API de superadministrador** (`platform_users`): el alta solo existe como servicio y comando.
2. **Permisos**: se crean los 13 roles pero no `permissions` ni `role_permissions`; hoy solo se distingue propietario/administrador.
3. **Correo**: se imprime en consola; falta elegir proveedor (O-08). Docker Compose sigue sin `worker` ni `beat`, así que el barrido no corre solo en local.
4. Sin reenvío manual de invitaciones ni invitaciones a otros usuarios.
5. La pantalla de aceptación (`/invitacion`) no existe en el frontend.
6. Los identificadores sembrados dentro de la función son UUID v4, no v7 (P-08).
7. No se preparan almacenamiento ni notificaciones posteriores al alta.
8. ISO-27: cubierto en parte (sesión sin tenant no alcanza datos); ISO-28: respuesta uniforme probada, tiempos no medidos.

## Bloque 5 — Autenticación y API de plataforma (hecho en backend)

**Qué existe**

| Pieza | Detalle |
|---|---|
| `platform_users` | Identidad separada, Argon2, 2FA TOTP obligatorio (secreto cifrado; un código no sirve dos veces), bloqueo de 15 min tras 5 fallos |
| Sesión | Cookie `restoos_sid` con claves propias, vence tras 1 h sin uso, se revalida en cada petición; CSRF también en el login |
| Roles | `superadmin`, `billing`, `support`, `auditor`; cada método declara su permiso y se deniega por defecto |
| API `/api/v1/platform/` | Sesión; restaurantes (listar, detalle, alta idempotente, reenviar invitación, módulos, límites); planes y precios; suscripciones (pagos, anulación, suspender, reactivar, cancelar, cambio de plan, extensión de gracia); política de cobranza; auditoría |
| Consola | `create_platform_user` |

**Pruebas** (`tests/test_platform_api.py`): vectores RFC 6238; repetición de código; cifrado del secreto; fallos de login indistinguibles; bloqueo y límite por origen; desactivación cierra sesiones; CSRF; separación entre sesiones de plataforma y de restaurante; **todas** las rutas rechazan anónimos y sesiones de restaurante; matriz rol × ruta; operaciones principales y su auditoría. **Control negativo**: al aceptar cualquier permiso fallan 4 pruebas. Verificación manual contra el servidor local (cuenta, TOTP, plan, alta, pago, suspensión, auditoría) correcta el 2026-11-27.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-26 | La clave que cifra el secreto TOTP se deriva de `DJANGO_SECRET_KEY` | Sin servicio de claves todavía; rotarla obliga a registrar de nuevo el segundo factor |
| D-27 | Cambiar los módulos de un plan no altera a los restaurantes ya suscritos | Evitar desactivaciones silenciosas; se aplican al cambiar de plan |
| D-28 | El alta por API envía la invitación dentro de la misma petición, después del COMMIT | En local no hay `worker`; si falla, el barrido reintenta |
| D-29 | El pago por API exige referencia | Impide registrar dos veces el mismo pago |
| D-30 | La prueba ISO-06 excluye `/platform/`, cubierta por la prueba de rechazo de todas sus rutas | No son recursos de un restaurante |

**Límites y pendientes de este bloque**

1. Sin recuperación ni cambio de contraseña, ni gestión de usuarios de plataforma por API (solo consola; sin comando para desactivar).
2. Sin códigos de respaldo del segundo factor.
3. Pagos reportados por el restaurante, panel global, tipo de cambio, tickets y soporte: sin implementar.
4. El detalle de un restaurante no muestra uso (empleados, sucursales): la plataforma no lee tablas de tenant (RF-PLT-13 pendiente de la función de métricas).
5. La API comparte servidor y dominio con la de restaurantes; falta restringirla por red en producción.
6. Listados paginados solo con `offset` (50 por página), sin total.
7. Sin pantallas de superadministrador en el frontend.

## Bloque 6 — Pantallas de acceso del restaurante (hecho)

**Qué existe**

| Pantalla | Detalle |
|---|---|
| `/ingresar` | Correo y contraseña; mensajes para credenciales no válidas, demasiados intentos, 2FA no disponible y fallo del servidor |
| `/ingresar/restaurante` | Selección y cambio de restaurante; con uno solo se entra directamente |
| `/invitacion#token=…` | Define la contraseña; el token se retira de la dirección |
| Panel `/app` | Exige sesión con restaurante; la cabecera muestra el restaurante activo, el cambio y el cierre de sesión |
| API | `GET /api/v1/auth/session/` (estado de la sesión) |

Al cambiar de restaurante o salir se descarta todo lo cargado en el navegador. La guarda del frontend es solo comodidad: la autorización la hace el servidor.

**Pruebas**: `frontend/src/test/auth.test.tsx` (14) y estado de sesión en `tests/test_identity_login.py`. Recorrido manual en el navegador contra el backend local (2026-11-27), a 1440 px y 375 px: invitación, segunda invitación del mismo correo, login, selección, cambio, cierre, redirección del panel y contraseña errónea. Sin desplazamiento horizontal a 375 px.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-31 | No se muestran las pestañas de PIN, el campo 2FA ni «¿Olvidaste tu contraseña?» del diseño | No hay función detrás todavía |
| D-32 | El botón principal usa `primary` y no `primary-container` | Contraste del texto blanco |
| D-33 | En móvil el panel del restaurante oculta el indicador de servidor | Deja sitio al nombre del restaurante; la falta de conexión la avisa el banner |

**Límites y pendientes de este bloque**

1. Sin recuperación de contraseña, 2FA de restaurante ni ingreso con PIN.
2. Las pantallas de superadministrador (`/admin`) siguen siendo de muestra y sin acceso protegido; no muestran datos.
3. El menú aún no se filtra por permisos ni módulos habilitados.
4. No se avisa en el panel del estado de la suscripción (gracia, restringido).
5. Sin pruebas automáticas en navegador real ni auditoría de accesibilidad.

## Bloque 7 — Permisos y roles (hecho)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Catálogo | `apps/core/catalog.py`: 117 permisos con sus roles base, transcritos de MATRIZ_ROLES_PERMISOS §3 y §4; volcado a la tabla global `permissions` |
| `role_permissions` | Permisos por rol de cada restaurante; el alta los siembra y la migración los concede a los restaurantes existentes (4 en desarrollo, verificado) |
| Cálculo efectivo | Por sucursal, sin combinar sucursales; cabecera `X-Branch-Id` validada; los permisos de módulos desactivados no cuentan |
| API | Cada vista de restaurante declara `required_permissions`; sin declarar se deniega. `GET /api/v1/me/`. Las sucursales visibles son las asignadas |
| Frontend | El menú muestra solo lo permitido y habilitado; `/app` abre la primera pantalla visible; aviso del estado de la suscripción |

**Pruebas** (`tests/test_permissions.py` y `auth.test.tsx`): SoD-4, 8, 9 y 10; herencia del propietario; base igual al catálogo; cada permiso del menú existe; RB-3 y RB-8; los 13 roles contra los endpoints de sucursales; cada vista declara permisos; catálogo de solo lectura; aislamiento; siembra completa; menú filtrado y avisos.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-34 | El catálogo vive en Python (`catalog.py`) y no en `permissions.yml` | Sin dependencia de YAML en producción; cambiarlo exige una migración |
| D-35 | Propietario, administrador, contador y auditor valen en todas las sucursales por su rol | No existe aún `memberships.all_branches` (RB-2) |
| D-36 | Sin `X-Branch-Id`, quien tiene una sola sucursal actúa en ella; con varias y sin rol global no tiene permisos de sucursal | Falla cerrado sin obligar a elegir cuando no hay elección |
| D-37 | `restoos_provisioner` suma `SELECT` en `permissions` e `INSERT` en `role_permissions` | Siembra de permisos; sigue sin leer tablas de negocio |
| D-38 | Cualquier miembro lista sus sucursales aunque su rol no tenga `core.branch.view` | Necesita saber dónde trabaja |
| D-39 | El permiso de aprobar pagos a proveedores se llama `purchasing.supplier_payment.authorize` | Todas las aprobaciones terminan en `.authorize` |

**Límites y pendientes de este bloque**

1. Sin API ni pantalla para crear empleados, editar roles o asignarlos (faltan SoD-5, 6, 7 y 13).
2. Los topes de autorización (`limit_value`) y la exclusión de campos sensibles (§4.1) llegan con sus módulos.
3. La transcripción de la matriz no está revisada línea a línea por ti.
4. El frontend no envía todavía `X-Branch-Id` ni permite elegir sucursal.

## Bloque 8 — Personal, terminales y PIN (hecho, con límites)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Tablas | `devices`, `membership_pins` (Argon2), `pin_terminal_states`, `pin_attempts` (solo inserción) |
| Terminales | «Vincular este navegador»: token firmado en cookie `HttpOnly`, `SameSite=Strict`; en la base solo su hash; revocar corta sus sesiones |
| PIN | Contadores A, B y C de P-26, serializados por terminal y persona; los bloqueos quedan en auditoría; restablecer el PIN los levanta |
| Sesión con PIN | 30 minutos, limitada a la sucursal de la terminal y sin administración (`core.*` salvo notificaciones); no sirve sin la cookie del equipo |
| Personal | Alta con PIN, restablecer PIN y dar de baja; el encargado solo gestiona mesero, cocina y cajero de su sucursal |
| Frontend | `/terminal` (PIN) y `/app/users` (personal y terminales) |

**Corrección de un fallo del bloque 2.** Con un navegador que ya tenía una sesión de restaurante, un intento de login fallido (respuesta 401) se revertía con la transacción de la petición y **el contador de bloqueo no se guardaba**. Las vistas de autenticación ahora declaran `sessionless` y el middleware no las envuelve. Dos pruebas fallan si se quita la corrección.

**Pruebas** (`tests/test_staff_pin.py`, 33 casos; `terminal.test.tsx`, 11): vinculación, cookie y hash; flujo y restricciones; revocación, robo de sesión y CSRF; contadores A, B y C, duplicación y concurrencia; permisos de alta y gestión; PIN no válido; baja; intentos inalterables. Recorrido manual en el navegador (alta, vinculación, PIN erróneo y correcto a 375 px, menú del mesero, 403 en personal) correcto el 2026-11-27.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-40 | Una sesión con PIN no tiene permisos de administración, ni siquiera para un propietario | Cuatro dígitos no sustituyen contraseña y segundo factor |
| D-41 | La sesión con PIN dura 30 minutos (valor propuesto, sin renovación) | Equipos compartidos |
| D-42 | Los roles de propietario, administrador, contador y auditor no se crean desde esta pantalla | Exigen identidad con correo (invitación) |
| D-43 | Se rechaza un PIN de un solo dígito repetido | Evitar los más triviales |
| D-44 | La pantalla de PIN muestra los nombres del personal de la sucursal a quien tenga el equipo vinculado | Es el diseño aprobado; revocar el equipo lo impide |

**Límites y pendientes de este bloque**

1. Sin notificaciones de bloqueo (solo auditoría) ni cambio de PIN propio desde la interfaz.
2. Sin autorización por PIN de supervisor: llega con las operaciones que la requieren.
3. Sin invitaciones de personal con correo, edición de roles ni asignación de varias sucursales (SoD-5, 6 y 13).
4. La duración de la sesión no se renueva con la actividad ni hay cierre por inactividad en pantalla.
5. Los WebSockets no comprueban todavía la revocación de la terminal.

## Bloque 9 — Segundo factor, recuperación e invitaciones (hecho)

**Qué existe**

| Pieza | Detalle |
|---|---|
| Segundo factor | TOTP para cuentas de restaurante, secreto cifrado, un código no sirve dos veces, 10 códigos de respaldo de un solo uso, activar y desactivar; obligatorio para propietario y administrador (P-17): sin él no tienen permisos |
| Recuperación | `/auth/password/forgot/` responde siempre igual; enlace de 30 minutos y un solo uso; como máximo uno cada dos minutos; restablecer cierra todas las sesiones y conserva el segundo factor |
| Sesiones | `session_version` por identidad: cambiar la contraseña o deshabilitar la cuenta cierra sus sesiones en la siguiente petición |
| Invitaciones | Por correo desde «Usuarios y terminales», incluidos los roles globales según quién invita; reenvío que anula el enlace anterior |
| Base de datos | La aplicación solo toca la seguridad mediante funciones `auth.*` |
| Frontend | Código en el ingreso, `/recuperar`, `/restablecer`, `/seguridad`, invitación por correo |

**Pruebas**: `tests/test_account_security.py` y `security.test.tsx`. Recorrido manual en el navegador (recuperación, contraseña nueva, redirección a activar el segundo factor, activación, invitación, 375 px) correcto el 2026-11-27.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-45 | Sin segundo factor, propietario y administrador conservan la lectura de sus sucursales pero ningún permiso | Pueden activarlo sin quedar fuera |
| D-46 | El correo de recuperación se envía en un hilo aparte | La demora no revela si la cuenta existe; con un `worker` pasará a una tarea |
| D-47 | La clave TOTP se muestra como texto y enlace, sin código QR | No se añadió una librería de QR |
| D-48 | El módulo TOTP pasó a `identity` y lo usa también la plataforma | Una sola implementación |

**Límites y pendientes de este bloque**

1. Sin código QR ni regeneración de códigos de respaldo (hay que desactivar y activar).
2. Quien pierde el segundo factor y los códigos no tiene vía de recuperación: hace falta un procedimiento de soporte.
3. Recuperación solo para cuentas de restaurante; el personal de plataforma no la tiene.
4. Sin cambio de contraseña desde la sesión ni rechazo de contraseñas filtradas (SEGURIDAD §2.2).
5. El correo sigue en consola (O-08); si el envío falla hay que pedir otro enlace.
6. Quien tiene varias sucursales y un rol no global sigue sin permisos mientras el frontend no envíe `X-Branch-Id`.

## Bloque 10 — Consola de superadministrador (hecho)

**Qué existe**

| Pantalla | Detalle |
|---|---|
| `/admin/ingresar` | Correo, contraseña y segundo factor |
| Clientes y restaurantes | Búsqueda, resumen, reenvío de invitación, módulos y límites propios |
| Onboarding | Alta completa; propone el identificador y reintenta con la misma clave de idempotencia |
| Vencimientos y cobranza | Suscripciones por estado, pagos (registrar y anular), suspender, reactivar, cancelar, cambiar de plan, extender gracia y política de vencimiento |
| Planes | Crear y editar con módulos (arrastran dependencias), límites y precios |
| Auditoría | Registro de plataforma |

El menú y las acciones se muestran según el rol; el servidor lo verifica igualmente.

**Pruebas**: `frontend/src/test/admin.test.tsx` (11). Recorrido manual contra el backend local (ingreso, lista, alta, pago, suspensión, edición de plan, precio, auditoría, 375 px) correcto el 2026-11-27.

**Decisiones**

| ID | Decisión | Motivo |
|---|---|---|
| D-49 | El menú muestra solo pantallas que existen: se retiran «Dashboard Global», «Métricas MRR / ARR» y «Licencias y Add-ons» | No hay función detrás (RF-PLT-14) |
| D-50 | Las pantallas usan los componentes propios y no replican al detalle los diseños de Stitch | Priorizar funciones reales; falta una pasada visual |

**Límites y pendientes de este bloque**

1. La lista de cobranza pide el nombre de cada restaurante por separado (hasta 50 peticiones); la API debería devolverlo.
2. El rol de cobranza identifica cada restaurante por un código, no por su nombre (no tiene permiso para verlos).
3. No se pueden ofrecer módulos como adicionales con precio desde la pantalla (la API sí lo admite).
4. Listados sin total ni orden configurable.
5. Sin gestión de cuentas de plataforma, panel global ni pagos reportados por restaurantes.

## Bloque 11 — Cierre de la fase 1

Selector de sucursal; edición de roles y asignaciones (SoD-5, 6, 7, 13); recuperación del segundo factor (códigos nuevos, restablecimiento por la plataforma y por consola); reporte de pagos y solicitudes de gracia con puentes `billing.*` (rol `restoos_billing`); notificaciones internas con avisos en vivo y reanudación; exportación de datos; servicios `worker` y `beat`; pantallas correspondientes. Revisión de criterios, excepciones y fallos corregidos en [FASE_1_CIERRE.md](FASE_1_CIERRE.md).

| ID | Decisión | Motivo |
|---|---|---|
| D-51 | Nadie agrega a un rol permisos que no tiene; los roles base no se renombran ni se eliminan y el de propietario está bloqueado | SoD-7 y 13 |
| D-52 | Reportar pagos y pedir gracia usan el permiso `core.subscription.view` y la clase `settle` | Permitido con la cuenta restringida (RN-SUB-6) |
| D-53 | Los avisos de suscripción exigen `core.settings.view`; los de PIN y terminal, `core.user.view` | RN-SUB-4 y P-26 |
| D-54 | La exportación es un JSON generado en la petición | Volumen pequeño en esta fase; pasará a tarea cuando haya ventas |
| D-55 | El mensaje en vivo es el sobre de TIEMPO_REAL §4, sin contenido; se reconoce por `seq` | El canal lo comparten todos los miembros |

## Siguientes pasos

Aprobar el cierre de la fase 1 y empezar la fase 2 (administración del restaurante).
