# Modelo multi-tenant

Decisión aprobada A-01: **una base PostgreSQL compartida, `tenant_id` en cada tabla de negocio y Row-Level Security (RLS)**. El aislamiento es obligatorio en la base de datos y en el backend; ninguna capa confía únicamente en la otra. Las tablas de plataforma y las de restaurantes son independientes.

## 1. Principios

1. **Defensa en profundidad**: el filtro por tenant existe en (a) el ORM, (b) la política RLS y (c) las pruebas automatizadas. Falla uno, los otros dos contienen el daño.
2. **El cliente nunca declara su tenant**. El tenant sale de la sesión autenticada (HTTP y WebSocket) o de un token de capacidad firmado (menú QR).
3. **Sin contexto de tenant no hay datos**. Si `app.tenant_id` no está definido, las políticas devuelven cero filas y rechazan escrituras.
4. **La sucursal es un segundo filtro**, aplicado por permisos de usuario; el aislamiento duro es por tenant.

## 2. Comparación de estrategias (resumen del análisis)

| Criterio | BD compartida + `tenant_id` + RLS (**elegida**) | Esquema por tenant | BD por tenant |
|---|---|---|---|
| Costo de infraestructura | Bajo | Medio | Alto |
| Aislamiento | Lógico, reforzado por RLS | Más fuerte | Máximo |
| Migraciones | Una vez | N veces (lento con muchos tenants) | N veces |
| Operación con 100–1000 tenants | Simple | Pesada (catálogo grande, pooling difícil) | Muy pesada |
| Reportes de plataforma | Directos | Uniones entre esquemas | Agregación externa |
| Riesgo principal | Una política mal escrita expone datos | Fugas por `search_path` | Costo y complejidad |
| Respaldo por tenant | Exportación filtrada | `pg_dump -n` | Backup por base |
| Recomendación | **Inicio y crecimiento previsto** | Descartada (A-01) | Opción futura para clientes empresariales con contrato específico |

Salida futura: una tabla `tenants.shard_key` queda reservada; mover un tenant grande a otra base no requiere cambiar el esquema.

## 3. Clasificación de tablas

| Tipo | Contiene `tenant_id` | RLS | Ejemplos | Rol de BD con acceso |
|---|---|---|---|---|
| **Plataforma** | No (o es una referencia) | No aplica | `identities`, `platform_users`, `plans`, `modules`, `plan_modules`, `tenants`, `subscriptions`, `subscription_payments`, `billing_policies`, `provisioning_jobs`, `support_grants`, `tenant_usage_daily`, `platform_audit_log`, `support_tickets` | `restoos_platform` (el rol de aplicación solo accede por vistas y funciones, §4.2) |
| **Tenant raíz** | Es el propio `tenants.id` | Vista `tenant_self_view` filtrada por `app.tenant_id` | `tenants` | `restoos_platform` (tabla); `restoos_app` solo la vista |
| **Negocio** | Sí, obligatorio | Sí | todo lo demás (menú, pedidos, caja, inventario…) | `restoos_app` |
| **Referencia global de solo lectura** | No (**sin** columna `tenant_id` nula: no hay tablas mixtas) | No (sin RLS; solo `SELECT`) | `currencies`, `currency_denominations`, `units_of_measure`, `unit_conversions_global`, `permissions` | `restoos_app` y `restoos_platform` (solo `SELECT`; escribe `restoos_owner` por migración) |
| **Sucursal** | `tenant_id` y `branch_id` | Sí por tenant; la sucursal se filtra en la aplicación (permisos) | `orders`, `cash_sessions`, `tables`… | `restoos_app` |

La lista completa y clasificada está en MODELO_DATOS §15. Regla: **toda tabla nueva debe clasificarse**. Una prueba automática recorre `information_schema` y falla si encuentra una tabla de negocio sin `tenant_id`, sin RLS habilitado o sin `FORCE ROW LEVEL SECURITY`.

## 4. Roles de base de datos y privilegios mínimos

**Riesgo detectado.** La versión inicial daba `BYPASSRLS` a `restoos_platform`. Un fallo (inyección, endpoint mal protegido, credencial robada) en la API de plataforma habría expuesto pedidos, clientes, ventas y empleados de **todos** los restaurantes. Se reemplaza por el modelo siguiente: **ningún rol de aplicación omite RLS**.

| Rol | Uso | Privilegios | `BYPASSRLS` |
|---|---|---|---|
| `restoos_owner` | Migraciones y DDL | Propietario de los objetos. La aplicación nunca lo usa | No (pero `FORCE RLS` lo sujeta) |
| `restoos_app` | Peticiones de tenant, WebSocket, Celery de tenant, **sesiones de soporte y exportaciones** | `SELECT/INSERT` y `UPDATE` limitado por columna en tablas de negocio (MODELO_DATOS §16); **sin acceso** a tablas de plataforma, excepto vistas y funciones de §4.2 | No |
| `restoos_platform` | API de superadmin y tareas de plataforma | Lectura y escritura **solo** en tablas de plataforma; `EXECUTE` en funciones de §4.3; **sin ningún privilegio** sobre tablas de negocio | No |
| `restoos_auth` | Propietario sin inicio de sesión de las funciones `auth.*` | Lee solo `identities` e `identity_memberships` (plataforma); ningún privilegio sobre tablas tenant | No |
| `restoos_provisioner` | Propietario sin inicio de sesión de las funciones `SECURITY DEFINER` | Privilegios de `INSERT` acotados a las tablas que siembra un tenant nuevo | No |
| `restoos_maintenance` | Limpiezas (claves de idempotencia, outbox vencido, tokens) | `DELETE` solo sobre esas tablas, vía funciones | No |
| `restoos_breakglass` | Emergencia (corrupción, incidente grave) | Acceso total | **Sí** |

`restoos_breakglass` no existe en la configuración de la aplicación, su credencial está sellada, su uso exige doble control y deja registro en el servidor de base de datos (O-23). Sustituye al antiguo rol de solo lectura con `BYPASSRLS`.

Django usa dos alias: `default` (`restoos_app`) y `platform` (`restoos_platform`), con un *database router*. **Regla: una operación lógica nunca abarca dos alias en la misma transacción** (P-21); si necesita ambos mundos, se usa una función puente o una saga con outbox.

### 4.1 Cómo se concede el mínimo

| Necesidad | Mecanismo |
|---|---|
| Crear restaurantes | `restoos_platform` inserta en tablas de plataforma y llama `provisioning.seed_tenant(tenant_id, seed_version)` (función `SECURITY DEFINER`) dentro de la misma transacción |
| Planes, suscripciones, módulos, límites | Tablas de plataforma; ningún dato de negocio involucrado |
| Registrar pagos SaaS | Tabla `subscription_payments` (plataforma) |
| Métricas agregadas | Tabla de plataforma `tenant_usage_daily`, **alimentada desde el tenant**: una tarea por tenant con `restoos_app` calcula conteos y llama `metrics.record_usage(...)`. La plataforma nunca lee tablas de negocio (O-20) |
| Soporte autorizado | Sesión de tenant de **solo lectura** con `restoos_app` y contexto de un único tenant (§4.4) |
| Exportación de datos | Tarea con `restoos_app` bajo el contexto del tenant |
| Aviso de vencimiento y suspensión | La plataforma cambia estados de suscripción; el tenant los consulta por vista |

### 4.2 Puentes controlados (de tenant hacia plataforma)

El rol de aplicación no ve tablas de plataforma. Solo estos objetos, todos de alcance **del tenant actual** (`app.tenant_id`), con `search_path` fijado y sin SQL dinámico:

| Objeto | Tipo | Función |
|---|---|---|
| `tenant_subscription_view` | Vista (`security_barrier`) | Plan, estado, límites y vencimiento del propio tenant |
| `tenant_modules_view` | Vista | Módulos habilitados del propio tenant |
| `billing.report_payment(...)` | Función `SECURITY DEFINER` | Crear un `payment_report` del propio tenant |
| `billing.request_grace_extension(...)` | Función | Solicitar extensión de gracia. Ambas funciones `billing.*` pertenecen al rol sin inicio de sesión `restoos_billing` |
| `metrics.record_usage(...)` | Función | Registrar el uso diario del propio tenant |
| `auth.get_credentials`, `auth.list_memberships`, `auth.resolve_membership`, `auth.record_login_result` | Funciones de `restoos_auth` (§5.0) | Autenticación; leen solo tablas de plataforma y no devuelven datos personales |

### 4.3 Puentes controlados (de plataforma hacia tenant)

| Función | Alcance | Efecto |
|---|---|---|
| `provisioning.seed_tenant(tenant_id, seed_version)` | Un tenant recién creado en estado `provisioning` | Crea roles base, ajustes iniciales, métodos de pago por defecto y la membresía del administrador. Idempotente (`tenant_seed_log`) |
| `auth.accept_invitation(token_hash, password_hash)` | Dueño `restoos_invitations`; ejecuta `restoos_app` | Canjea una invitación de un solo uso, crea o vincula la identidad y activa la membresía invitada (D-22) |
| `provisioning.disable_tenant_access(tenant_id)` | Un tenant | Marca sesiones para revocación (no lee datos de negocio) |
| `support.open_grant(...)` / `support.close_grant(...)` | Tabla de plataforma | Gestiona las autorizaciones de soporte (§4.4) |

Cada función verifica que el `tenant_id` recibido exista, fija `app.tenant_id` internamente, **no acepta listas de tenants** y registra su ejecución en `platform_audit_log`. Ninguna devuelve filas de negocio.

### 4.3.1 Permisos y protección de `provisioning.seed_tenant`

| Aspecto | Definición |
|---|---|
| Propietario | `restoos_provisioner`: rol sin inicio de sesión, `NOBYPASSRLS`, dueño de la función |
| Quién puede ejecutarla | `REVOKE ALL … FROM PUBLIC`; `GRANT EXECUTE` **solo** a `restoos_platform` |
| Endurecimiento | `SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`, nombres calificados, sin SQL dinámico |
| Precondiciones que verifica | El tenant existe, está en `provisioning` y `seed_version` es una versión conocida; en otro caso aborta sin efectos |
| Concurrencia | `pg_advisory_xact_lock(hashtext(tenant_id::text))` al inicio, más `UNIQUE(tenant_id, seed_version)` |
| Contexto de tenant | Fija `app.tenant_id` **dentro** de la función para que la política `WITH CHECK` acepte las inserciones y **restaura** el valor previo al terminar |
| Idempotencia | `INSERT … ON CONFLICT DO NOTHING` contra restricciones naturales y registro en `tenant_seed_log` |
| Auditoría | Escribe en `platform_audit_log` |

**Lista permitida de privilegios de `restoos_provisioner`** (debe coincidir con la matriz de MODELO_DATOS §15; la prueba ISO-23 compara contra `information_schema.role_table_grants`):

| Tabla | Privilegio | Clase | Motivo |
|---|---|---|---|
| `roles`, `role_permissions` | `INSERT` | F | Roles base |
| `tenant_settings`, `payment_methods` | `INSERT` | F | Valores por defecto |
| `memberships`, `employee_profiles` | `INSERT` | B, F | Membresía del administrador invitado |
| `membership_branch_roles` | `INSERT` | F | Asignación inicial (si ya hay sucursal) |
| `tenant_event_counters` | `INSERT` | B | Flujo `t` del tenant |
| `tenant_seed_log` (plataforma) | `INSERT`, `SELECT` | A | Registrar la versión sembrada; **sin `UPDATE` ni `DELETE`** |
| `branches` | `INSERT` | F | Sucursal inicial, necesaria para asignar el rol Propietario (D-21) |
| `tenants` (plataforma) | `SELECT` | B | Comprobar estado `provisioning` |
| `platform_audit_log` | `INSERT` | A | Auditoría |

No tiene ningún `UPDATE`, `DELETE` ni `SELECT` sobre tablas de negocio, y ninguna otra tabla aparece en su lista.

**Cómo se prueba la recuperación ante fallos** (todas con base de datos real, fase 1):

| Prueba | Método | Resultado esperado |
|---|---|---|
| Atomicidad (ISO-25) | Un *hook* de prueba (parámetro de sesión disponible solo en pruebas) lanza una excepción tras cada paso de la siembra | Cero filas del tenant en todas las tablas |
| Idempotencia (ISO-24) | Ejecutar la función dos veces | Sin duplicados |
| Concurrencia (ISO-26) | Dos conexiones simultáneas | Una siembra |
| Caída tras el `COMMIT` | Matar el proceso antes de encolar el trabajo posterior | El barrido completa el trabajo y envía la invitación una sola vez (AC-F1c) |
| Reintento de la solicitud | Misma `Idempotency-Key` tras perder la respuesta | Devuelve el tenant existente (AC-F1b) |
| Privilegios (ISO-23) | Comparar los grants reales con la lista permitida | Coinciden exactamente |

### 4.4 Soporte

La sesión de soporte no usa un rol privilegiado: crea una **sesión de tenant de solo lectura** (`SET TRANSACTION READ ONLY`, contexto de un único tenant, rol `restoos_app`) vinculada a un `support_grant` (motivo, ticket, vencimiento de 1 hora, aprobación del tenant opcional). Un fallo del código de soporte queda limitado a un tenant y sin escritura. Ver SEGURIDAD §10.

### 4.5 Riesgos residuales

| Riesgo | Mitigación |
|---|---|
| Error en una función `SECURITY DEFINER` | Pocas funciones, revisadas, con pruebas ISO-17 a ISO-19; `search_path` fijo; `REVOKE ALL ... FROM PUBLIC` |
| Credencial de `restoos_platform` robada | Solo alcanza tablas de plataforma y funciones acotadas; no hay acceso a negocio |
| Credencial de `restoos_app` robada | Sin contexto de tenant no se ve nada; un atacante con la credencial **podría fijar cualquier `app.tenant_id`**: es el riesgo principal de RLS basada en variable de sesión. Mitigación: la credencial vive solo en los procesos de aplicación, red privada, rotación, y detección de conexiones anómalas. Revisar `O-22` (RLS adicional) tras el piloto |
| Uso de `restoos_breakglass` | Doble control y registro (O-23) |

## 5. Contexto de tenant en HTTP

```mermaid
sequenceDiagram
  participant C as Navegador
  participant M as Middleware de sesión
  participant T as TenantMiddleware
  participant V as Vista DRF
  participant P as PostgreSQL
  C->>M: Petición con cookie de sesión
  M->>T: Usuario autenticado
  T->>T: Leer tenant_id y membership_id de la sesión autenticada (Redis)
  T->>P: BEGIN (ATOMIC_REQUESTS)
  T->>P: select set_config('app.tenant_id', :tenant, true)
  T->>P: select set_config('app.membership_id', :membership, true)
  T->>P: Revalidar: membresía activa, tenant activo y suscripción (con RLS ya activa)
  T->>P: Validar la sucursal pedida contra membership_branch_roles
  V->>P: Consultas (RLS filtra por tenant)
  V-->>C: Respuesta
  T->>P: COMMIT (el contexto se descarta)
```

Reglas de implementación:

1. `set_config(..., true)` equivale a `SET LOCAL`: dura **solo la transacción**. Es compatible con PgBouncer en modo transacción y evita fugas entre peticiones (P-03).
2. Todas las vistas se ejecutan en `ATOMIC_REQUESTS = True`. Una petición sin transacción no tiene contexto y no ve datos.
3. La **sucursal activa** llega en la cabecera `X-Branch-Id`. El servidor la valida contra `membership_branch_roles`; si el usuario no pertenece a esa sucursal, responde `403`. La sucursal no es un dato de confianza.
4. Un identificador de otro tenant en la URL devuelve `404` (no `403`) para no revelar su existencia.
5. Las consultas por ID siempre pasan por el *manager* del tenant; la RLS es la segunda barrera.
6. **Nunca se consulta `memberships` (ni ninguna tabla tenant) antes de fijar el contexto.** El middleware solo lee la sesión (Redis), fija el contexto y **vuelve a validar** en la misma transacción que la membresía sigue activa, que el tenant sigue vigente y que la sucursal pertenece a la membresía. Si algo falla, revoca la sesión y responde `401`. Solo entonces se ejecutan consultas de negocio.

### 5.0 Inicio de sesión y selección de tenant

El problema: `memberships` está protegida por RLS y, antes de iniciar sesión, no hay tenant. La resolución usa **solo** datos de plataforma (`identities` e `identity_memberships`) mediante funciones `auth.*`, y fija el contexto de tenant **antes** de tocar cualquier tabla tenant.

```mermaid
sequenceDiagram
  participant U as Usuario
  participant A as API de autenticación
  participant F as Funciones auth.* (dueño restoos_auth)
  participant R as Redis
  participant P as PostgreSQL con RLS
  U->>A: POST /auth/login (correo, contraseña)
  A->>F: auth.get_credentials(correo)
  F-->>A: hash y estado (o un hash ficticio si no existe)
  A->>A: Verificar contraseña y 2FA en tiempo constante
  A->>R: Sesión previa al tenant (solo identity_id)
  A->>F: auth.list_memberships(identity_id de la sesión)
  F-->>A: Restaurantes de ESA identidad (tenant, membresía, nombre)
  A-->>U: Lista para elegir
  U->>A: POST /auth/select (membership_id)
  A->>F: auth.resolve_membership(identity_id de la sesión, membership_id)
  F-->>A: tenant_id y estado, o nada si no pertenece
  A->>R: Sesión con tenant_id y membership_id
  Note over A,P: Desde aquí cada petición fija el contexto y revalida con RLS (§5)
```

**Funciones `auth.*`.**

| Aspecto | Definición |
|---|---|
| Propietario | `restoos_auth`: rol **sin inicio de sesión**, `NOBYPASSRLS`, dueño del esquema `auth` y de las funciones |
| Tablas que lee | Solo de **plataforma**: `identities` e `identity_memberships` (índice de plataforma mantenido por un trigger `SECURITY DEFINER` sobre `memberships`). **No tiene privilegios sobre ninguna tabla tenant**, de modo que RLS no interviene |
| Privilegios de `restoos_auth` | `SELECT` sobre `identities` (columnas de credenciales y estado) e `identity_memberships`; `INSERT/UPDATE` sobre `identity_memberships`; `UPDATE` de `identities.failed_login_count` y `last_login_at` |
| Quién las ejecuta | `EXECUTE` solo para `restoos_app`; `REVOKE ALL … FROM PUBLIC`. `restoos_platform` no las necesita |
| Parámetros | `list_memberships` y `resolve_membership` reciben el `identity_id` **de la sesión del servidor**, nunca del cliente; devuelven únicamente filas de esa identidad |
| Endurecimiento | `SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`, nombres calificados, sin SQL dinámico, sin listas de identidades |
| `auth.get_credentials` | Devuelve `identity_id`, hash, estado y 2FA para un correo; devuelve un registro ficticio constante si no existe |
| Datos que nunca devuelven | Nombres de empleados, teléfonos, roles, sucursales, importes |

**Terminales con PIN.** El dispositivo presenta un **token firmado** (HMAC) con `tenant_id` y `device_id`. El servidor verifica la firma, fija el contexto y entonces consulta `devices` y `memberships` bajo RLS (revocación, PIN). No necesita funciones `auth.*`.

**Evitar enumeración de cuentas y de restaurantes.**

1. Credenciales inválidas, cuenta inexistente, cuenta bloqueada y contraseña errónea producen la **misma respuesta**, con tiempos comparables (verificación contra un hash ficticio y retardo mínimo).
2. El 2FA se pide **después** de verificar la contraseña; nunca antes.
3. La lista de restaurantes solo se obtiene tras autenticarse y solo contiene los de esa identidad.
4. No existe un inicio de sesión por *slug* de restaurante que responda distinto si el restaurante existe. Si se ofrece un acceso con marca propia, responde igual para cualquier *slug* hasta autenticar.
5. Recuperación de contraseña e invitaciones: respuesta uniforme (SEGURIDAD §2.2).
6. Límite de frecuencia por IP y por huella del correo, con retroceso; el bloqueo por intentos no revela si la cuenta existe.

### 5.1 Políticas RLS (patrón)

```sql
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE  ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON orders
  USING      (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);
```

- `current_setting(..., true)` no falla si falta; `nullif` evita convertir una cadena vacía; la comparación contra `NULL` no es verdadera y no devuelve filas.
- `WITH CHECK` impide **escribir** una fila con otro `tenant_id`.
- Una función `tenant_default()` devuelve el `tenant_id` del contexto y se usa como `DEFAULT` de columna, de modo que el código de aplicación no lo elige.
- Las tablas hijas llevan su propio `tenant_id` (no se infiere por la clave foránea) y una **clave foránea compuesta** `(tenant_id, parent_id)` para impedir referenciar un padre de otro tenant. Para que esa clave exista, **cada tabla tenant declara `UNIQUE (tenant_id, id)`**.
- En las tablas de sucursal, el `branch_id` también se copia a los hijos y se incluye en la clave compuesta (`(tenant_id, branch_id, parent_id)`) cuando el hijo no puede pertenecer a otra sucursal que su padre.
- Las políticas se definen **por comando** (`FOR SELECT`, `FOR INSERT`, `FOR UPDATE`, `FOR DELETE`). Una tabla de solo inserción **no tiene** políticas de `UPDATE` ni de `DELETE`, por lo que RLS ya las deniega (MODELO_DATOS §16).

### 5.2 Django ORM

| Mecanismo | Función |
|---|---|
| `TenantModel` (abstracto) | Añade `tenant` (UUID), `created_at`, `updated_at`, `created_by` y un *manager* `objects` que filtra por el tenant del contexto actual |
| Contexto en `contextvars` | Se llena en el middleware; se usa en señales, tareas y consumidores |
| Manager sin filtro `unscoped` | Existe solo para plataforma y migraciones; el *linter* prohíbe su uso en apps de tenant |
| `save()` | Rellena `tenant_id` desde el contexto; si el objeto trae otro `tenant_id`, lanza excepción |
| Migraciones | Una migración añade `tenant_id`, RLS y política juntos. Una prueba valida que ninguna migración deje una tabla sin política |

## 6. Contexto de tenant en WebSocket

```mermaid
sequenceDiagram
  participant C as Cliente (PWA)
  participant A as ASGI + AuthMiddleware
  participant W as Consumer (Channels)
  participant R as Redis (channel layer)
  C->>A: Handshake wss:// con cookie de sesión y Origin
  A->>A: Validar Origin, sesión y vigencia de suscripción
  A->>W: scope.user, scope.tenant_id
  W->>W: Autorizar sucursales y canales según permisos
  W->>R: group_add t:{tenant}:b:{branch}:{canal}
  Note over W,R: El cliente solo envía "subscribe" con branch_id y canal,<br/>el servidor decide si lo permite
  R-->>W: Eventos del grupo
  W-->>C: Eventos filtrados
```

Reglas:

1. El nombre del grupo **siempre incluye el tenant** (`t:{tenant}:b:{branch}:...`). El servidor lo construye; el cliente jamás envía el nombre del grupo.
2. En cada `connect` y en cada `subscribe` se valida el permiso por sucursal y por canal (p. ej. `kitchen.view`, `cash.view`).
3. Si el rol o la sucursal del usuario cambian, el servidor publica `session.permissions_changed` y el consumidor se reconecta o cierra las suscripciones afectadas.
4. Una consulta a la base dentro de un consumidor abre una transacción corta con el mismo `set_config` (utilidad `tenant_context(tenant_id)`).
5. Revocar la sesión cierra el WebSocket con código `4401`.

## 7. Contexto de tenant en Celery y tareas programadas

- Todo mensaje de tarea lleva `tenant_id` en sus cabeceras. El *wrapper* `@tenant_task` abre la transacción, ejecuta `set_config` y limpia el contexto al terminar.
- Las tareas **de plataforma** (vencimientos, recordatorios) se ejecutan con `restoos_platform`, trabajan **solo sobre tablas de plataforma** y, cuando necesitan datos de un tenant (resumen de uso), encolan una subtarea de tenant con `restoos_app`.
- Una tarea sin `tenant_id` y sin marcador explícito `platform=True` se rechaza.
- Los reintentos preservan la cabecera. Las tareas deben ser idempotentes (ARQUITECTURA §9).

## 8. Sucursales

```mermaid
erDiagram
  TENANT ||--o{ BRANCH : tiene
  TENANT ||--o{ MEMBERSHIP : emplea
  MEMBERSHIP ||--o{ MEMBERSHIP_BRANCH_ROLE : "asignado a"
  BRANCH ||--o{ MEMBERSHIP_BRANCH_ROLE : "con"
  ROLE ||--o{ MEMBERSHIP_BRANCH_ROLE : "define permisos"
```

- Toda entidad operativa lleva `branch_id` (mesas, cajas, almacenes, pedidos…). Los datos globales del tenant (menú base, proveedores, clientes) pueden ser compartidos y se publican por sucursal mediante tablas de disponibilidad.
- Un usuario con `all_branches = true` (propietario) ve todas; el resto, solo las que figuran en `membership_branch_roles`.
- Reportes consolidados exigen el permiso `reports.consolidated.view` y un rol con alcance de tenant.
- Cajas e inventarios **no se mezclan** entre sucursales: una `cash_session` y un `stock_balance` pertenecen a una sola sucursal. Las transferencias entre sucursales son operaciones explícitas (RN-INV).

## 9. Plataforma frente a tenant

| Pregunta | Respuesta |
|---|---|
| ¿Dónde viven los usuarios del superadmin? | `platform_users` (tabla de plataforma, otra identidad, sin pertenencia a tenants) |
| ¿Un correo puede ser superadmin y empleado? | Sí, son dos cuentas distintas con credenciales distintas |
| ¿El superadmin ve pedidos de un tenant? | No por la API de plataforma, que no tiene privilegios sobre tablas de negocio. Solo mediante sesión de soporte de solo lectura (§4.4) |
| ¿Cómo se crea un tenant? | Una transacción sobre el alias `platform` (tablas de plataforma + `provisioning.seed_tenant`) con `provisioning_jobs` idempotente; ver FLUJOS F1 |
| ¿Cómo se suspende? | Cambia el estado de la suscripción; el middleware lo consulta (caché corta) y aplica RN-SUB |
| ¿Qué ve el tenant de la plataforma? | Vistas de solo lectura de su plan, módulos y límites (§4.2) |
| ¿Cómo obtiene la plataforma métricas? | Tablas agregadas que el propio tenant alimenta (`metrics.record_usage`) |

### 9.1 Identidades y compatibilidad con RLS

Una persona puede trabajar en varios restaurantes. El modelo separa **quién es** (credenciales) de **qué es en cada restaurante** (datos personales y permisos):

| Elemento | Dónde vive | Contiene | ¿RLS? | Quién lo lee |
|---|---|---|---|---|
| Identidad global | `identities` (plataforma) | Correo, hash de contraseña, 2FA, estado. **Ningún dato personal** | No | Solo funciones `auth.*` |
| Perfil de empleado | `employee_profiles` (tenant) | Nombre, teléfono, documento, foto, notas | Sí | Su tenant |
| Membresía | `memberships` (tenant) | Relación identidad–tenant, estado, PIN, `all_branches`, correo de invitación | Sí | Su tenant |
| Roles y sucursales | `membership_branch_roles` (tenant) | Rol por sucursal | Sí | Su tenant |
| Sesiones | Redis + `auth_sessions` (tenant) | Sesión de **una membresía** | Sí | Su tenant |
| Dispositivos | `devices` (sucursal) | Terminales vinculadas | Sí | Su tenant |

Reglas que evitan fugas por identidad compartida:

1. El rol de aplicación **no tiene `SELECT` sobre `identities`** ni sobre `identity_memberships`. La autenticación usa las funciones de §5.0 (propietario `restoos_auth`), que leen únicamente tablas de plataforma.
2. Todo dato de negocio referencia `membership_id`, nunca `identity_id`. Así ningún informe de un tenant puede unir con otro por identidad.
3. Un administrador de tenant **no puede** ver si un correo existe en otro tenant: invitar siempre envía un correo; aceptar crea o vincula la identidad sin revelar el resultado.
4. Un administrador **no puede cambiar la contraseña ni el 2FA** de una identidad compartida: puede desactivar la membresía, revocar sesiones y restablecer el PIN. El cambio de contraseña lo hace la propia persona por correo.
5. Datos personales de un empleado (nombre, teléfono) no se comparten entre tenants aunque sea la misma identidad.
6. Empleados sin correo (solo PIN) tienen membresía con `identity_id` nulo.
7. Al desactivar una membresía, la identidad y las demás membresías no cambian.

## 10. Acceso público (menú QR, reservas)

El cliente final no tiene sesión de usuario. El QR codifica un **token firmado con HMAC** (clave de plataforma) que contiene `{tenant_id, token_id, exp}`. Procedimiento: (1) se verifica la firma **antes** de abrir transacción; (2) se abre la transacción con el `tenant_id` del token; (3) se consulta `qr_tokens` bajo RLS para confirmar que `token_id` existe, no está revocado y sigue vigente; (4) solo se exponen las acciones del canal (`qr.read_menu`, `qr.create_order`). El token se revoca al cerrar la sesión de la mesa. Límite de frecuencia por IP y por token.

## 11. Pruebas de aislamiento (obligatorias en CI, P-16)

| ID | Prueba | Resultado esperado |
|---|---|---|
| ISO-01 | Recorrer todas las tablas de negocio: `tenant_id` no nulo, RLS habilitado y forzado, política presente | Sin excepciones |
| ISO-02 | Con el contexto del tenant A, `SELECT` de cada tabla con datos de A y B | Solo filas de A |
| ISO-03 | Sin contexto (`app.tenant_id` vacío), `SELECT` en cada tabla | 0 filas |
| ISO-04 | `INSERT` con `tenant_id` de B bajo el contexto de A | Error por `WITH CHECK` |
| ISO-05 | `UPDATE` y `DELETE` de una fila de B bajo el contexto de A | 0 filas afectadas |
| ISO-06 | API: pedir por ID un recurso de B con la sesión de A, en **cada endpoint** (generado desde OpenAPI) | `404` |
| ISO-07 | API: manipular `branch_id` en cuerpo, consulta y cabecera hacia una sucursal ajena o de otro tenant | `403` o `404`, nunca datos |
| ISO-08 | WebSocket: suscribirse a un grupo de B; enviar `tenant_id` en el mensaje | Rechazo; ningún evento de B |
| ISO-09 | Celery: tarea sin `tenant_id` o con contexto de otro | Rechazo o 0 filas |
| ISO-10 | Reportes y exportaciones: ejecutar con A y verificar que no contengan IDs de B | Sin cruces |
| ISO-11 | Clave foránea compuesta: crear `order_item` de A que apunte a una `order` de B | Violación de integridad |
| ISO-12 | Conexión reutilizada por PgBouncer: dos peticiones consecutivas de tenants distintos en la misma conexión, incluida una petición que falla a mitad de transacción | El segundo no ve datos del primero |
| ISO-13 | Rol `restoos_app` consulta una tabla de plataforma | `permission denied` |
| ISO-14 | Token QR con firma alterada, expirado, o con tenant cambiado | Rechazo |
| ISO-15 | Caché y Redis: claves de caché con prefijo de tenant; una clave sin prefijo falla en la revisión | Sin colisiones |
| ISO-16 | Rol `restoos_platform`: `SELECT`, `INSERT`, `UPDATE` y `DELETE` sobre **cada** tabla de negocio | `permission denied` en todas |
| ISO-17 | Funciones `SECURITY DEFINER`: llamar `provisioning.seed_tenant` con un tenant que no esté en `provisioning` o inexistente | Rechazo, sin efectos |
| ISO-18 | Funciones puente invocadas con contexto del tenant A pidiendo datos del tenant B (`billing.report_payment`, `metrics.record_usage`) | Rechazo; solo actúan sobre el tenant del contexto |
| ISO-19 | Revisión estática: ninguna función puente acepta una lista de tenants ni usa SQL dinámico; `search_path` fijado | Sin excepciones |
| ISO-20 | `restoos_app`: `SELECT` sobre `identities` | `permission denied` |
| ISO-21 | Sesión de soporte: intentar `INSERT/UPDATE/DELETE` y cambiar `app.tenant_id` a mitad de sesión | Rechazo (solo lectura; contexto inmutable en la sesión) |
| ISO-22 | Ningún rol de aplicación tiene `BYPASSRLS` (consulta a `pg_roles`) | Falso para `owner`, `app`, `platform`, `provisioner`, `maintenance` |
| ISO-23 | Rol `restoos_provisioner`: sus privilegios (`information_schema.role_table_grants`) coinciden exactamente con la lista permitida de MODELO_DATOS §15 | Sin privilegios de más ni de menos |
| ISO-24 | `provisioning.seed_tenant` ejecutada dos veces para el mismo tenant y versión | Sin filas duplicadas; segunda ejecución sin efecto |
| ISO-25 | Inyección de fallo en cada paso de `seed_tenant` | Reversión completa: cero filas del tenant en cualquier tabla |
| ISO-26 | Dos conexiones ejecutan `seed_tenant` a la vez para el mismo tenant | Una siembra; la otra espera y no duplica |
| ISO-27 | Petición con sesión previa al tenant (solo identidad) que intenta alcanzar cualquier tabla tenant | Sin filas o `permission denied`; ninguna consulta a tablas tenant antes del contexto |
| ISO-28 | Inicio de sesión con correo inexistente, contraseña errónea y cuenta bloqueada | Mismo código de estado, mismo cuerpo, tiempos comparables |
| ISO-29 | `restoos_auth`: privilegios sobre cualquier tabla tenant, y `list_memberships` con una identidad ajena a la sesión | Sin privilegios; no devuelve filas de otra identidad |

Estas pruebas se ejecutan con datos de **al menos dos tenants** y con cada rol de la matriz. Una falla bloquea el despliegue.

## 12. Casos límite

| Caso | Tratamiento |
|---|---|
| Usuario que pertenece a dos tenants | La membresía es por tenant; al iniciar sesión elige el tenant. Las sesiones y permisos son independientes |
| Tenant en `restricted` | El middleware añade el contexto; las vistas de escritura de ventas/comandas devuelven `402` con el estado de suscripción |
| Exportación del tenant | Trabajo asíncrono con el contexto del tenant; archivo con nombre no adivinable, enlace temporal |
| Migración de datos entre tenants | Operación de plataforma con aprobación y registro; fuera de la API pública |
| Eliminación de un tenant | No existe como operación automática. La cancelación conserva datos según la política de retención (O-04) |
| Identificadores secuenciales visibles | El número de pedido es por sucursal y se acompaña de UUID interno; ninguna URL usa el número como identificador |
| Búsqueda global (`Ctrl+K`) | Siempre dentro del tenant y de las sucursales permitidas |
