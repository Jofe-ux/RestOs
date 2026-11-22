# Modelo de datos

Base de datos: PostgreSQL compartida (A-01). Este documento define las entidades, relaciones, restricciones y enumeraciones que sostienen los flujos de FLUJOS_OPERATIVOS y las reglas de REGLAS_NEGOCIO. Los nombres de tabla están en inglés, los textos de interfaz en español.

## 1. Convenciones

| Tema | Regla |
|---|---|
| Clave primaria | `id uuid` (UUID v7 donde sea posible, P-08) |
| Tenant | Toda tabla de negocio: `tenant_id uuid NOT NULL` + RLS (MODELO_MULTI_TENANT). Las tablas hijas repiten `tenant_id` y usan **clave foránea compuesta** `(tenant_id, parent_id)` |
| Sucursal | Entidades operativas: `branch_id uuid NOT NULL` |
| Auditoría de fila | `created_at`, `updated_at` (timestamptz, UTC), `created_by` |
| Concurrencia | `version integer NOT NULL DEFAULT 1` en `orders`, `table_sessions`, `cash_sessions`, `reservations`, `purchase_orders` |
| Dinero | `numeric(14,2)`; moneda en el tenant (`tenants.currency`) y copiada en documentos (`currency char(3)`) |
| Cantidades de stock | `numeric(14,4)` |
| Estados | `text` con `CHECK` contra la lista de la sección 11; nunca booleanos múltiples para un mismo concepto |
| Borrado | Datos de catálogo: `is_active`; datos financieros, de inventario y auditoría: **sin borrado** (P-10). Las correcciones son registros compensatorios |
| Texto libre | Siempre con límite de longitud |
| Instantáneas | Los documentos copian lo necesario (nombre y precio del producto, nombre del empleado) para que cambios posteriores no alteren el histórico |
| Zona horaria | Se almacena UTC; el día operativo (`business_date`) se calcula con la zona del tenant y se guarda en cajas y pedidos |
| Actores | Toda columna que identifica a una persona dentro de un tenant (`created_by`, `user_id`, `responsible_user_id`, `opened_by`, `approved_by`, …) **referencia `memberships.id`**, nunca `identities.id`. En la base de datos se nombran `*_membership_id`; este documento conserva los nombres cortos por legibilidad |
| `branch_id` | **No se hereda**: toda tabla operativa lo declara explícitamente, incluidos los hijos (`order_items`, `kitchen_ticket_items`, `payment_allocations`…). La coherencia con el padre se garantiza con clave foránea compuesta `(tenant_id, branch_id, parent_id)` |
| `UNIQUE (tenant_id, id)` | Toda tabla tenant lo declara para permitir claves foráneas compuestas |
| Tablas globales | No existen tablas con `tenant_id` nulo. Lo global y lo particular están en **tablas distintas** (ver `unit_conversions_global` y `tenant_unit_conversions`) |

## 2. Plataforma

> Las listas de campos de las secciones 2 a 10 no repiten siempre `tenant_id`, `branch_id`, `created_at`, `updated_at` ni `UNIQUE (tenant_id, id)`. La matriz de §15 es la que fija el aislamiento de cada tabla.

```mermaid
erDiagram
  PLATFORM_USER ||--o{ PLATFORM_AUDIT_LOG : genera
  PLAN ||--o{ PLAN_MODULE : incluye
  MODULE ||--o{ PLAN_MODULE : "se ofrece en"
  PLAN ||--o{ SUBSCRIPTION : "asignado a"
  TENANT ||--o{ SUBSCRIPTION : tiene
  SUBSCRIPTION ||--o{ SUBSCRIPTION_PAYMENT : recibe
  SUBSCRIPTION ||--o{ PAYMENT_REPORT : "reportado por tenant"
  BILLING_POLICY ||--o{ SUBSCRIPTION : "regla de vencimiento"
  TENANT ||--o{ TENANT_MODULE : activa
  MODULE ||--o{ TENANT_MODULE : "habilitado en"
  TENANT ||--o{ SUPPORT_TICKET : abre
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `platform_users` | `id`, `email` (único), `password_hash`, `role` (`superadmin`, `billing`, `support`, `auditor`), `totp_secret`, `is_active` | Independiente de `users` |
| `modules` | `code` (PK, p. ej. `inventory`), `name`, `depends_on text[]`, `is_core` | Catálogo; `core` siempre activo |
| `plans` | `id`, `name` (Básico, Profesional, Empresarial), `is_active`, `trial_days`, `sort` | Editable; los precios están en `plan_prices` |
| `plan_prices` | `plan_id`, `billing_cycle` (`monthly`,`annual`), `currency`, `amount`, `valid_from` | Sin precio hasta definirlo (O-06); histórico por `valid_from` |
| `plan_modules` | `plan_id`, `module_code`, `included`, `addon_price` | `UNIQUE(plan_id, module_code)` |
| `plan_limits` | `plan_id`, `key` (`max_branches`,`max_users`,`max_pos_terminals`,`max_kds_screens`,`storage_mb`,`qr_orders_month`), `value` (`NULL` = ilimitado) | `UNIQUE(plan_id, key)` |
| `tenants` | `id`, `slug` (único), `trade_name`, `legal_name`, `tax_id`, `email`, `phone`, `country`, `city`, `currency` (por defecto `BOB`), `timezone` (por defecto `America/La_Paz`), `locale` (por defecto `es`), `status` (`provisioning`,`active`,`failed_provisioning`,`closed`), `shard_key` (reservado) | `legal_name` y `tax_id` opcionales (datos del negocio, no fiscales). Tabla de plataforma; el tenant ve solo `tenant_self_view` |
| `tenant_modules` | `tenant_id`, `module_code`, `enabled`, `source` (`plan`,`addon`,`manual`), `enabled_at` | Los datos de un módulo desactivado se conservan |
| `tenant_limit_overrides` | `tenant_id`, `key`, `value` | Sobrescribe el plan |
| `billing_policies` | `id`, `name`, `notice_days int[]` (por defecto `{15,7,3,1}`), `grace_days` (por defecto **7**), `post_grace_mode` (`restricted`,`suspended`), `allow_close_cash`, `allow_resolve_orders`, `allow_export` | Configurable; una política por defecto y una opcional por tenant |
| `subscriptions` | `id`, `tenant_id`, `plan_id`, `billing_policy_id`, `status` (ver §11), `billing_cycle`, `billing_currency`, `agreed_amount`, `discount_pct`, `started_on`, `current_period_start`, `current_period_end`, `grace_until`, `trial_ends_on`, `cancel_requested_at`, `version` | Una suscripción vigente por tenant: `UNIQUE(tenant_id) WHERE status NOT IN ('cancelled')`; moneda de cobro independiente de la del tenant |
| `subscription_payments` | `id`, `subscription_id`, `amount`, `currency`, `exchange_rate` (si aplica), `method`, `reference`, `paid_on`, `period_start`, `period_end`, `attachment_id`, `registered_by`, `voided_at`, `void_reason`, `voided_by` | Sin borrado; anulación con motivo; `UNIQUE(method, reference)` para advertir duplicados |
| `payment_reports` | `id`, `subscription_id`, `reported_by_membership_id`, `amount`, `currency`, `paid_on`, `reference`, `attachment_id`, `status` (`pending`,`verified`,`rejected`), `resolved_by`, `resolved_payment_id` | Pantallas #6–#10. El tenant la crea con `billing.report_payment` (función puente) |
| `grace_extensions` | `subscription_id`, `requested_by`, `reason`, `status`, `approved_by`, `extra_days`, `expires_at` | Solicitudes del tenant (O-14) |
| `support_tickets` | `id`, `tenant_id`, `opened_by`, `subject`, `status`, `assignee_id` | Fase 8 |
| `identities` | `id`, `email` (citext, único), `password_hash`, `mfa_secret_enc`, `mfa_enabled`, `email_verified_at`, `status` (`active`,`locked`,`disabled`), `password_changed_at`, `failed_login_count`, `created_at` | **Solo credenciales.** Sin nombre, teléfono ni documento. El rol de aplicación no la lee |
| `auth_tokens` | `id`, `kind` (`invite`,`recovery`,`email_verify`), `identity_id` (nulo en invitaciones), `tenant_id`, `membership_id`, `token_hash`, `expires_at`, `used_at` | Se guarda solo el hash; un solo uso |
| `identity_memberships` | `identity_id`, `membership_id`, `tenant_id`, `tenant_display_name`, `status`, `updated_at` | **Índice de plataforma** mantenido por un trigger `SECURITY DEFINER` de `memberships`; permite a `auth.*` listar restaurantes sin leer tablas tenant. `UNIQUE(membership_id)` |
| `provisioning_jobs` | `id`, `idempotency_key` (único), `tenant_id`, `status` (`requested`,`db_committed`,`notified`,`completed`,`failed`), `payload_hash`, `seed_version`, `attempts`, `last_error`, `requested_by`, `created_at` | F1; reanudable |
| `tenant_seed_log` | `tenant_id`, `seed_version`, `applied_at` | `UNIQUE(tenant_id, seed_version)`; hace idempotente la siembra |
| `support_grants` | `id`, `tenant_id`, `platform_user_id`, `reason`, `ticket_id`, `approved_by_membership_id`, `expires_at`, `opened_at`, `closed_at` | Autoriza una sesión de soporte de solo lectura |
| `tenant_usage_daily` | `tenant_id`, `day`, `orders_count`, `active_memberships`, `branches_count`, `storage_mb`, `qr_orders_count` | Alimentada por `metrics.record_usage` desde el tenant; **sin importes** salvo decisión O-20 |
| `platform_audit_log` | como `audit_log` pero sin RLS | Solo `INSERT` |

## 3. Organización del restaurante, identidad y seguridad

### 3.1 Qué dato pertenece a qué

| Concepto | Entidad | Ámbito | Contiene | No contiene |
|---|---|---|---|---|
| Identidad global | `identities` | Plataforma | Correo, hash, 2FA, estado | Datos personales, tenant, roles |
| Perfil del empleado | `employee_profiles` | Tenant | Nombre, teléfono, documento, foto, fecha de ingreso, notas | Credenciales |
| Membresía | `memberships` | Tenant | `identity_id` (nulo si solo PIN), estado, `pin_hash`, `all_branches`, correo de invitación, fechas | Contraseña |
| Roles | `roles`, `role_permissions` | Tenant | Conjuntos de permisos del tenant | — |
| Asignaciones | `membership_branch_roles` | Sucursal | Quién tiene qué rol en qué sucursal | — |
| Sesiones | Redis (estado vivo) + `auth_sessions` (índice) | Tenant | Membresía, terminal, sucursal activa, dispositivo, vigencia, revocación | Contraseñas |
| Dispositivos | `devices` | Sucursal | Terminales vinculadas, huella del dispositivo, última actividad | — |
| Turnos | `shifts` | Sucursal | Horario y asistencia | — |

Reglas de consistencia: (1) `memberships.identity_id` es único por tenant (`UNIQUE(tenant_id, identity_id)` cuando no es nulo) y su correo de invitación vive en el tenant; (2) todo dato de negocio apunta a `memberships.id`; (3) ninguna consulta de un tenant puede alcanzar datos de otro por la identidad compartida (MODELO_MULTI_TENANT §9.1); (4) el PIN es de la membresía, por lo que un empleado con dos restaurantes tiene dos PIN independientes.

```mermaid
erDiagram
  IDENTITY ||--o{ MEMBERSHIP : "vincula (opcional)"
  TENANT ||--o{ MEMBERSHIP : emplea
  MEMBERSHIP ||--|| EMPLOYEE_PROFILE : "datos personales"
  MEMBERSHIP ||--o{ MEMBERSHIP_BRANCH_ROLE : asignaciones
  BRANCH ||--o{ MEMBERSHIP_BRANCH_ROLE : "en sucursal"
  ROLE ||--o{ MEMBERSHIP_BRANCH_ROLE : "con rol"
  ROLE ||--o{ ROLE_PERMISSION : concede
  PERMISSION ||--o{ ROLE_PERMISSION : "incluido en"
  TENANT ||--o{ BRANCH : tiene
  BRANCH ||--o{ BUSINESS_HOUR : define
  BRANCH ||--o{ DEVICE : registra
  MEMBERSHIP ||--o{ AUTH_SESSION : abre
  DEVICE ||--o{ AUTH_SESSION : "origen"
  BRANCH ||--o{ SHIFT : programa
  MEMBERSHIP ||--o{ SHIFT : cumple
```

### 3.2 Tablas

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `employee_profiles` | `id`, `tenant_id`, `membership_id` (único), `full_name`, `phone`, `national_id`, `photo_attachment_id`, `hire_date`, `notes` | `UNIQUE(tenant_id, membership_id)`; datos personales con acceso por permiso `core.user.view` |
| `memberships` | `id`, `tenant_id`, `identity_id` (nulo), `invited_email`, `status` (`invited`,`active`,`suspended`,`ended`), `pin_hash`, `pin_set_at`, `pin_failed_count`, `pin_locked_until`, `all_branches bool`, `invited_at`, `accepted_at`, `ended_at` | `UNIQUE(tenant_id, identity_id) WHERE identity_id IS NOT NULL`; desactivar no borra |
| `branches` | `id`, `tenant_id`, `name`, `code`, `address`, `phone`, `timezone` (hereda), `is_active`, `order_prefix` | `UNIQUE(tenant_id, code)` |
| `business_hours` | `branch_id`, `weekday`, `opens`, `closes`, `service_type` | |
| `roles` | `id`, `tenant_id`, `name`, `is_system`, `base_code` (PRO, ADM, …), `is_locked` | `UNIQUE(tenant_id, name)`; el rol Propietario está bloqueado |
| `permissions` | `code` (PK, global, solo lectura) | Catálogo de MATRIZ_ROLES_PERMISOS (P-30) |
| `role_permissions` | `role_id`, `permission_code`, `limit_value` (opcional: tope de autorización) | |
| `membership_branch_roles` | `membership_id`, `branch_id`, `role_id` | `UNIQUE(membership_id, branch_id, role_id)`; un usuario puede sumar roles en la misma sucursal (P-21 de la matriz) |
| `auth_sessions` | `id`, `tenant_id`, `membership_id`, `device_id`, `branch_id`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`, `ip`, `user_agent` | Índice para listar y revocar; la sesión viva está en Redis |
| `devices` | `id`, `branch_id`, `name`, `kind` (`pos`,`waiter`,`kds`,`display`), `token_hash`, `last_seen_at`, `revoked_at` | Vinculación por el administrador |
| `tenant_settings` | `tenant_id`, `key`, `value jsonb` | Valores de REGLAS_NEGOCIO §17 |
| `branch_settings` | `branch_id`, `key`, `value jsonb` | Sobrescribe el tenant |
| `shifts` | `id`, `branch_id`, `membership_id`, `planned_start`, `planned_end`, `started_at`, `ended_at`, `status` | Pantalla #24 (P1) |

## 4. Menú y catálogo

```mermaid
erDiagram
  CATEGORY ||--o{ PRODUCT : agrupa
  PRODUCT ||--o{ PRODUCT_VARIANT : "tiene"
  PRODUCT ||--o{ PRODUCT_MODIFIER_GROUP : "asocia"
  MODIFIER_GROUP ||--o{ PRODUCT_MODIFIER_GROUP : "asociado"
  MODIFIER_GROUP ||--o{ MODIFIER : contiene
  PRODUCT ||--o{ PRODUCT_BRANCH_AVAILABILITY : "disponible en"
  BRANCH ||--o{ PRODUCT_BRANCH_AVAILABILITY : ""
  PRODUCT ||--o{ PRICE_RULE : "precio por canal u horario"
  COMBO ||--o{ COMBO_ITEM : compone
  PRODUCT ||--o{ COMBO_ITEM : "incluido"
  PROMOTION ||--o{ PROMOTION_TARGET : aplica
  PRODUCT ||--o{ PRODUCT_BRANCH_STATION : "excepción por sucursal"
  KITCHEN_STATION ||--o{ PRODUCT_BRANCH_STATION : "prepara en"
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `categories` | `id`, `tenant_id`, `name`, `sort`, `is_active` | `UNIQUE(tenant_id, name)` |
| `products` | `id`, `category_id`, `name`, `description`, `internal_code`, `image_id`, `base_price`, `estimated_cost`, `prep_minutes`, `station_code`, `requires_kitchen`, `tax_rate`, `is_active`, `kind` (`simple`,`combo`) | `UNIQUE(tenant_id, internal_code)`; `base_price >= 0` |
| `product_variants` | `product_id`, `name`, `price_delta` o `price`, `sort`, `is_default` | Una `is_default` por producto |
| `modifier_groups` | `id`, `name`, `min_select`, `max_select`, `is_required` | `min <= max` |
| `modifiers` | `id`, `group_id`, `name`, `price_delta`, `ingredient_id` (opcional, para consumo), `is_active` | |
| `product_modifier_groups` | `product_id`, `group_id`, `sort` | |
| `product_branch_availability` | `product_id`, `branch_id`, `is_available`, `is_sold_out`, `sold_out_reason`, `available_from/until` | `UNIQUE(product_id, branch_id)` |
| `price_rules` | `product_id`, `branch_id` (opcional), `channel` (`dine_in`,`takeaway`,`delivery`,`qr`), `weekday_mask`, `time_from/until`, `price` o `pct_adjust` | Precio efectivo: regla más específica vigente; si no, `base_price` |
| `combos` y `combo_items` | `combo_id`, `product_id`, `quantity`, `price_rule` | |
| `promotions` y `promotion_targets` | `name`, `kind` (`pct`,`amount`,`special_price`), `valid_from/until`, `schedule`, `branch_id` | |
| `kitchen_stations` | `id`, `branch_id`, `code`, `name`, `is_default`, `is_virtual`, `printer_id`, `target_minutes` | `UNIQUE(branch_id, code)`; una `is_default` por sucursal; la estación virtual `NONE` (productos sin preparación) la crea el alta de la sucursal. El `code` (p. ej. `GRILL`, `BAR`) es el vínculo con el menú compartido |
| `product_branch_stations` | `product_id`, `branch_id`, `station_id` | **Excepción por sucursal**: `UNIQUE(product_id, branch_id)`; clave compuesta `(tenant_id, branch_id, station_id)` para que la estación sea de esa sucursal |
| `catalog_snapshots` | `id`, `branch_id`, `channel`, `version` (monótona por sucursal y canal), `generated_at`, `content_hash`, `line_count`, `retained_until` | `UNIQUE(branch_id, channel, version)`; clase A; se conserva al menos `offline_snapshot_ttl` + 72 h |
| `catalog_snapshot_lines` | `snapshot_id`, `branch_id`, `product_id`, `variant_id`, `modifier_id`, `price`, `allowed_prices numeric[]`, `is_available_hint` | `UNIQUE(snapshot_id, product_id, variant_id, modifier_id)`; `price` y `allowed_prices` salen de `price_rules` vigentes durante la ventana del arrendamiento; la disponibilidad es solo orientativa: el servidor la revalida siempre |

Los productos y modificadores son **del tenant**; la disponibilidad y los precios por sucursal se resuelven con `product_branch_availability` y `price_rules`.

**Catálogo descargado para uso sin conexión.** El servidor genera `catalog_snapshots` (una versión por sucursal y canal cada vez que cambia el menú, los precios o su vigencia) con sus líneas `catalog_snapshot_lines` (producto, variante, modificador, precio y conjunto de precios admisibles por vigencia). Al descargarlo, el servidor firma un **token de arrendamiento** (HMAC) con `{tenant_id, branch_id, channel, snapshot_version, content_hash, issued_at, expires_at}`: las fechas las pone el servidor, no el dispositivo. Detalle de reglas en REGLAS_NEGOCIO RN-OFF-1…13.

**Producto → estación, por sucursal (el menú es compartido, la operación no).** El producto declara un `station_code` de **tenant** (`GRILL`, `BAR`, `COLD`…), no una estación concreta. Al enviar un ítem, el servidor resuelve la estación de **esa sucursal** en este orden: (1) `product_branch_stations` (excepción explícita); (2) la estación de la sucursal cuyo `code` coincide con `station_code`; (3) la estación `is_default` de la sucursal; (4) si el producto tiene `requires_kitchen = false`, la estación virtual `NONE`; (5) si nada resuelve, el envío se rechaza con `409 station_unresolved` y la configuración de la sucursal lo señala **antes** de que un producto activo quede sin estación (validación al activar el producto en la sucursal). El resultado se guarda como instantánea en `order_items.station_id`, de modo que cambiar la configuración no altera pedidos ya enviados. Así un mismo producto puede prepararse en la parrilla de una sucursal y en la cocina caliente de otra sin duplicar el menú.

## 5. Salón y pedidos

```mermaid
erDiagram
  BRANCH ||--o{ DINING_AREA : tiene
  DINING_AREA ||--o{ TABLE : contiene
  TABLE ||--o{ TABLE_SESSION : "se ocupa en"
  TABLE_SESSION ||--o{ TABLE_SESSION_TABLE : "mesas unidas"
  TABLE_SESSION ||--o{ ORDER : genera
  ORDER ||--o{ ORDER_ROUND : "rondas"
  ORDER_ROUND ||--o{ ORDER_ITEM : incluye
  ORDER_ITEM ||--o{ ORDER_ITEM_MODIFIER : personaliza
  ORDER ||--o{ ORDER_EVENT : historial
  ORDER_ITEM ||--o{ ITEM_VOID : "cancelación"
  ORDER ||--o{ APPROVAL : "autorizaciones"
  CUSTOMER ||--o{ ORDER : realiza
  USER ||--o{ ORDER : atiende
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `dining_areas` | `id`, `branch_id`, `name`, `layout jsonb`, `is_active` | `layout` guarda el plano del editor (#18) |
| `tables` | `id`, `branch_id`, `area_id`, `code`, `capacity_min`, `capacity_max`, `shape`, `x`, `y`, `rotation`, `status_override` (`out_of_service`), `is_active` | `UNIQUE(branch_id, code)` |
| `table_sessions` | `id`, `branch_id`, `status` (`open`,`closed`,`cancelled`), `bill_requested_at`, `guests`, `assigned_membership_id`, `opened_by`, `opened_at`, `closed_at`, `cleaning_status` (`pending`,`done`), `version` | **Sin `table_id`**: las mesas de la sesión están en `table_session_tables`. `bill_requested_at` reemplaza al estado `bill_requested` (es una marca, no un estado) |
| `table_session_tables` | `session_id`, `table_id`, `branch_id`, `is_primary`, `is_active` | **`UNIQUE(table_id) WHERE is_active`**: una mesa solo puede estar activa en una sesión. Al cerrar la sesión, `is_active` pasa a falso en la misma transacción |
| `orders` | `id`, `branch_id`, `table_session_id` (nulo en para llevar, delivery y QR sin mesa), `customer_id`, `service_type` (`dine_in`,`takeaway`,`delivery`,`qr`), `channel`, `number` (secuencia por sucursal y día), `business_date`, `lifecycle_status`, `payment_status`, `split_mode` (nulo, `items`,`quantities`,`persons`,`percentages`), `responsible_user_id`, `subtotal`, `discount_total`, `tax_total`, `service_charge`, `tip_total`, `total`, `paid_total`, `currency`, `notes`, `idempotency_key`, `version`, `opened_at`, `closed_at` | `UNIQUE(branch_id, business_date, number)`; `UNIQUE(tenant_id, idempotency_key)`; `total = subtotal - discount_total + tax_total + service_charge`; `paid_total` se mantiene con bloqueo y se concilia (ARQUITECTURA §9) |
| `order_rounds` | `id`, `branch_id`, `order_id`, `round_no`, `sent_at`, `sent_by`, `idempotency_key` | `UNIQUE(order_id, round_no)`; `UNIQUE(tenant_id, idempotency_key)` **permanente** (P-05) |
| `order_items` | `id`, `branch_id`, `order_id`, `round_id` (nulo si no enviado), `product_id`, `variant_id`, `name_snapshot`, `unit_price_snapshot`, `quantity`, `line_total`, `notes`, `allergy_flag`, `station_id` (resuelta al enviar), **`service_status`** (`unsent`,`sent`,`served`,`voided`), **`consumption_status`** (`not_applicable`,`consumed`,`skipped`,`reversed`,`wasted`), **`price_basis`** (`live`,`snapshot`), `snapshot_id`, **`price_status`** (`confirmed`,`pending_review`), `shown_price`, `voided_reason`, `version` | `quantity > 0`; `service_status = 'voided'` exige `voided_reason`; `sent` o `served` exigen `round_id`; `price_status = 'pending_review'` **impide cobrar** el pedido hasta resolverse. **No guarda el estado de preparación**: lo da `kitchen_ticket_items` (P-23) |
| `order_item_modifiers` | `order_item_id`, `modifier_id`, `name_snapshot`, `price_delta_snapshot`, `quantity` | |
| `item_voids` | `id`, `branch_id`, `idempotency_key`, `order_item_id`, `quantity`, `stage` (`before_send`,`not_started`,`started`,`served`), `kitchen_status_at_void`, `kitchen_confirmed_started` (bool), `reason_code`, `notes`, `requested_by`, `approval_id`, `waste_record_id`, `return_movement_id` | La etapa se **calcula en el servidor** desde `kitchen_ticket_items.status` al autorizar; cocina puede reclasificar (RN-ORD-7). Una anulación posterior al envío nunca elimina filas. Solo inserción |
| `order_events` | `id`, `order_id`, `occurred_at`, `actor_id`, `event_type`, `payload jsonb` | Solo inserción; historial visible en #27 |
| `approvals` | `id`, `kind` (`discount`,`void`,`cancel_order`,`refund`,`reopen`,`payment_void`,`stock_adjust`,`cash_difference`), `entity_type`, `entity_id`, `requested_by`, `reason`, `status` (`pending`,`approved`,`rejected`,`expired`), `decided_by`, `decided_at`, `expires_at` | `decided_by <> requested_by` (CHECK, SoD-1) |

**Separación de estados y fuente de verdad.** El pedido no tiene un único `status`. Cada estado tiene **un solo propietario**:

| Estado | Tabla propietaria | Se lee en otros lugares por |
|---|---|---|
| Ciclo de vida del pedido | `orders.lifecycle_status` | — |
| Pago | `orders.payment_status` (derivado de los pagos) | — |
| Servicio del ítem (sin enviar, enviado, servido, anulado) | `order_items.service_status` | — |
| **Preparación del ítem** | **`kitchen_ticket_items.status`** | Vista `v_order_item_state` (join por `order_item_id`); no se copia a `order_items` |
| Estado del ticket | Derivado de sus ítems (`v_kitchen_ticket_status`) | — |
| Sesión de mesa | `table_sessions.status` | Estado visible de mesa (derivado) |
| Caja | `cash_sessions.status` | — |

Primero se detallaron como `order_items.prep_status`; se retiró para evitar dos estados de la misma preparación. Los ítems de productos sin preparación (`requires_kitchen = false`) generan un `kitchen_ticket_item` en la estación virtual "sin preparación" ya en estado `ready`. Sus transiciones válidas están en REGLAS_NEGOCIO.

## 6. Cocina, caja y pagos

```mermaid
erDiagram
  ORDER_ROUND ||--o{ KITCHEN_TICKET : "se divide por estación"
  KITCHEN_STATION ||--o{ KITCHEN_TICKET : recibe
  KITCHEN_TICKET ||--o{ KITCHEN_TICKET_ITEM : contiene
  ORDER_ITEM ||--|| KITCHEN_TICKET_ITEM : "origina"
  CASH_REGISTER ||--o{ CASH_SESSION : "se abre en"
  CASH_SESSION ||--o{ CASH_MOVEMENT : registra
  CASH_SESSION ||--o{ PAYMENT : recibe
  ORDER ||--o{ PAYMENT : "se cobra con"
  PAYMENT ||--o{ PAYMENT_ALLOCATION : "se aplica a"
  PAYMENT_METHOD ||--o{ PAYMENT : clasifica
  ORDER ||--o{ DISCOUNT_APPLICATION : "descuentos"
  PAYMENT ||--o{ REFUND : "se reembolsa con"
  CASH_SESSION ||--o{ CASH_COUNT : "conteos"
  CASH_COUNT ||--o{ CASH_COUNT_LINE : "por denominación"
  CASH_SESSION ||--o{ CASH_SESSION_REPORT : "reportes X y Z"
  ORDER ||--o{ RECEIPT : "comprobantes"
  RECEIPT ||--o{ RECEIPT_PAYMENT : "cubre"
  PAYMENT ||--o{ RECEIPT_PAYMENT : "se documenta en"
  KITCHEN_TICKET_ITEM ||--o{ KITCHEN_TICKET_CHANGE : "cambios por confirmar"
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `kitchen_tickets` | `id`, `branch_id`, `order_id`, `round_id`, `station_id`, `priority`, `received_at`, `archived_at`, `archived_by` | `UNIQUE(round_id, station_id)`. **Sin columna de estado**: se deriva de sus ítems (vista `v_kitchen_ticket_status`: `new` si todos `pending`, `in_progress`, `ready`, `cancelled`) |
| `kitchen_ticket_items` | `id`, `branch_id`, `ticket_id`, `order_item_id`, **`status`** (`pending`,`received`,`preparing`,`ready`,`cancelled`), `received_at`, `received_by`, `started_at`, `ready_at`, `changed_by`, `version` | **Fuente única del estado de preparación.** `UNIQUE(order_item_id)`. Transiciones: `pending → received → preparing → ready`; `cancelled` desde cualquiera salvo `ready` servido. Se actualiza con `UPDATE … WHERE status = <anterior>` |
| `kitchen_ticket_changes` | `id`, `branch_id`, `ticket_item_id`, `change_type` (`modified`,`cancelled`,`note_added`), `payload jsonb`, `created_at`, `acked_at`, `acked_by`, `already_started` (bool) | Confirmación **operativa** de lectura de cambios por la estación (≠ ack técnico, TIEMPO_REAL §5.1) |
| `cash_registers` | `id`, `branch_id`, `name`, `is_active` | |
| `cash_sessions` | `id`, `branch_id`, `register_id`, `status` (`open`,`closing`,`closed`), `opened_by`, `opened_at`, `opening_count_id`, `opening_float` (copia de la suma del conteo), `closed_by`, `closed_at`, `closing_count_id`, `counted_cash`, `expected_cash`, `difference`, `difference_approval_id`, `business_date`, `shift_label`, `idempotency_key_open`, `idempotency_key_close`, `version` | `UNIQUE(register_id) WHERE status IN ('open','closing')`; `closed` exige `closing_count_id` y que `counted_cash` sea la suma del conteo; `expected_cash` se calcula con la fórmula de RN-CAJ-4 y se guarda al cerrar |
| `currency_denominations` | `currency`, `value`, `kind` (`note`,`coin`), `sort` | **Global**, sin `tenant_id`, solo lectura. BOB: 200, 100, 50, 20, 10 (billetes); 5, 2, 1, 0,50 (monedas) |
| `cash_counts` | `id`, `tenant_id`, `branch_id`, `cash_session_id`, `kind` (`opening`,`closing`,`spot_check`), `counted_by`, `counted_at`, `total`, `finalized_at` | `UNIQUE(cash_session_id, kind) WHERE kind IN ('opening','closing')`; editable solo hasta `finalized_at` |
| `cash_count_lines` | `cash_count_id`, `branch_id`, `denomination_value`, `quantity`, `subtotal` | `UNIQUE(cash_count_id, denomination_value)`; `quantity >= 0`; `subtotal = value × quantity`; `total` del conteo = suma de líneas (trigger al finalizar); la moneda de la denominación debe coincidir con la del tenant |
| `cash_session_reports` | `id`, `branch_id`, `cash_session_id`, `kind` (`x`,`z`), `number`, `generated_by`, `generated_at`, `totals jsonb` | `UNIQUE(cash_session_id) WHERE kind = 'z'`; los reportes X/Z pertenecen a **la sesión de caja**, no a un pedido ni a un comprobante. Documento interno, no fiscal |
| `cash_movements` | `id`, `branch_id`, `idempotency_key`, `session_id`, `kind` (`cash_in`,`cash_out`,`expense`,`tip_payout`,`refund_cash_out`,`adjustment`), `amount` (siempre positivo; el sentido lo da `kind`; `adjustment` lleva `direction`), `reason`, `approved_by`, `expense_id`, `refund_id` | Solo inserción. **Representa únicamente movimientos físicos del cajón distintos de los cobros** (los cobros en efectivo están en `payments`). El efectivo inicial vive en `cash_counts` |
| `payment_methods` | `id`, `tenant_id`, `code` (`cash`,`card`,`qr`,`transfer`,`other`), `name`, `is_active`, `requires_reference`, `branch_ids` | Los métodos de tarjeta y QR son **registro manual** (A-05, A-13) |
| `payments` | `id`, `branch_id`, `session_id`, `order_id`, `method_id`, `amount` (aplicado al pedido), `tip_amount`, `tendered` (efectivo entregado por el cliente), `change_given`, `reference`, `status` (`confirmed`,`voided`), `payer_label`, `idempotency_key`, `created_by`, `voided_by`, `void_reason` | `amount > 0`; `tip_amount >= 0`; en efectivo `tendered - change_given = amount + tip_amount`; `UNIQUE(tenant_id, idempotency_key)` permanente; bloqueo `FOR UPDATE` del pedido controla el sobrepago |
| `payment_allocations` | `id`, `branch_id`, `payment_id`, `order_id`, `kind` (`item_quantity`,`item_amount`,`person_share`,`percentage`,`amount`), `order_item_id`, `quantity`, `person_no`, `percentage`, `amount` | Ver restricciones abajo |
| *(sin tabla `tips`)* | La propina se registra en `payments.tip_amount` y su entrega al personal en `cash_movements(tip_payout)` | Una sola fuente; se retiró la tabla `tips` por redundante |
| `discount_applications` | `id`, `order_id`, `order_item_id`, `kind` (`pct`,`amount`,`courtesy`,`promotion`), `value`, `amount`, `reason`, `approval_id`, `applied_by` | |
| `refunds` | `id`, `branch_id`, `payment_id`, `amount`, `refund_method` (`cash`,`card`,`qr`,`transfer`,`other`), `reference`, `reason`, `approval_id`, `cash_session_id` (solo si `cash`), `created_by`, `idempotency_key` | `UNIQUE(tenant_id, idempotency_key)`; `amount <= pagado − ya reembolsado`; **solo `refund_method = cash`** crea un `cash_movements(refund_cash_out)` en la sesión **abierta** actual; los demás son registros manuales sin efecto en el efectivo esperado. Solo inserción |
| `receipts` | `id`, `branch_id`, `idempotency_key`, `order_id` (**obligatorio**), `series`, `number`, `customer_name`, `customer_tax_id`, `lines jsonb`, `totals jsonb`, `issued_by`, `issued_at`, `status` (`issued`,`voided`), `void_reason`, `print_count`, `last_printed_at` | `UNIQUE(branch_id, series, number)`; un pedido puede tener **varios comprobantes** (cuenta dividida). Las reimpresiones incrementan `print_count` y quedan en `audit_log`; no crean otro comprobante. **No es documento fiscal** |
| `receipt_payments` | `receipt_id`, `payment_id`, `branch_id`, `amount` | Une comprobantes y pagos; `SUM(amount)` por pago ≤ `payments.amount + tip_amount`; verificado al confirmar la transacción |

### Restricciones de `payment_allocations`

| Regla | Mecanismo |
|---|---|
| Un modo de división por pedido (`orders.split_mode`) | Se fija en la primera asignación; cambiarlo exige anular los pagos aplicados |
| Campos según `kind` | `CHECK`: `item_quantity` → `order_item_id`, `quantity` > 0; `item_amount` → `order_item_id`, `amount`; `person_share` → `person_no`; `percentage` → `percentage` entre 0 y 100; `amount` → solo `amount` |
| La suma de asignaciones de un pago es igual al pago | `SUM(amount) = payments.amount` verificado en un trigger diferido al `COMMIT` |
| No exceder un ítem | Por `order_item_id` y pagos confirmados: `SUM(quantity) <= order_items.quantity` y `SUM(amount) <= order_items.line_total` (con `FOR UPDATE` del pedido) |
| Porcentajes | `SUM(percentage)` de pagos confirmados del pedido ≤ 100 |
| Personas | Reparto de `total` en `n` partes en **centavos enteros**; el resto se asigna de a un centavo a las primeras partes en orden de `person_no`. Las partes suman exactamente el total |
| Pago anulado | Libera sus asignaciones al pasar a `voided` (las filas no se borran; las consultas filtran por pago confirmado) |
| Suma total del pedido | `SUM(payments.amount confirmados) <= orders.total` |

### Idempotencia permanente: operación → restricción

Toda operación crítica (P-05) lleva su clave **en la fila de negocio**. El alcance es siempre el tenant: `UNIQUE (tenant_id, idempotency_key)` (parcial `WHERE … IS NOT NULL` cuando la columna es opcional). Las tablas de plataforma usan `UNIQUE (idempotency_key)` porque no tienen tenant.

| Operación crítica | Tabla y columna | Restricción única | Protección adicional |
|---|---|---|---|
| Crear pedido (salón, QR, delivery) | `orders.idempotency_key` | `(tenant_id, idempotency_key)` | `UNIQUE(branch_id, business_date, number)` |
| Enviar ronda | `order_rounds.idempotency_key` | `(tenant_id, idempotency_key)` | `UNIQUE(order_id, round_no)` |
| Registrar pago | `payments.idempotency_key` | `(tenant_id, idempotency_key)` | Bloqueo del pedido y saldo |
| Emitir comprobante | `receipts.idempotency_key` | `(tenant_id, idempotency_key)` | `UNIQUE(branch_id, series, number)` |
| Abrir caja | `cash_sessions.idempotency_key_open` | `(tenant_id, idempotency_key_open)` parcial | `UNIQUE(register_id) WHERE status IN ('open','closing')` |
| Cerrar caja | `cash_sessions.idempotency_key_close` | `(tenant_id, idempotency_key_close)` parcial | `FOR UPDATE` y transición `closing → closed` |
| Movimiento de caja | `cash_movements.idempotency_key` | `(tenant_id, idempotency_key)` | Solo inserción |
| Reembolso | `refunds.idempotency_key` | `(tenant_id, idempotency_key)` | Tope contra lo cobrado |
| Anulación de ítem | `item_voids.idempotency_key` | `(tenant_id, idempotency_key)` | `UNIQUE` por cantidad pendiente del ítem |
| Ajuste de stock | `stock_adjustments.idempotency_key` | `(tenant_id, idempotency_key)` | — |
| Transferencia de stock | `stock_transfers.idempotency_key` | `(tenant_id, idempotency_key)` | Transición `in_transit → received` condicionada |
| Recepción de compra | `purchase_receipts.idempotency_key` | `(tenant_id, idempotency_key)` | `UNIQUE(tenant_id, po_id, supplier_document_ref)` y topes por ítem |
| Pago a proveedor | `supplier_payments.idempotency_key` | `(tenant_id, idempotency_key)` | Estado `proposed → approved → paid` |
| Canje de puntos | `loyalty_transactions.idempotency_key` | `(tenant_id, idempotency_key)` | Saldo bajo bloqueo |
| Consumo de stock por venta | `stock_movements` | `(tenant_id, source_type, source_id, kind, warehouse_id, ingredient_id)` parcial para `sale_out` | Evita doble descuento aunque se reejecute el manejador |
| Pago de suscripción (plataforma) | `subscription_payments.idempotency_key` | `(idempotency_key)` | `FOR UPDATE` del reporte |
| Alta de tenant (plataforma) | `provisioning_jobs.idempotency_key` | `(idempotency_key)` | `UNIQUE(slug)` |

**Reintento tras purgarse la clave temporal.** Una violación de la restricción permanente no es un error para el cliente: el servicio carga el recurso existente, compara los campos críticos (importe, pedido, método) y devuelve el mismo resultado si coinciden o `422 idempotency_key_reuse` si difieren.

## 7. Inventario y recetas

```mermaid
erDiagram
  UNIT_OF_MEASURE ||--o{ UNIT_CONVERSION : convierte
  WAREHOUSE ||--o{ STOCK_BALANCE : guarda
  INGREDIENT ||--o{ STOCK_BALANCE : "se almacena como"
  STOCK_BALANCE ||--o{ STOCK_MOVEMENT : "ledger"
  PRODUCT ||--o| RECIPE : "se compone de"
  RECIPE ||--o{ RECIPE_INGREDIENT : lista
  INGREDIENT ||--o{ RECIPE_INGREDIENT : "usado en"
  STOCK_ADJUSTMENT ||--o{ STOCK_MOVEMENT : genera
  WASTE_RECORD ||--o{ STOCK_MOVEMENT : genera
  STOCK_TRANSFER ||--o{ STOCK_TRANSFER_LINE : "líneas"
  STOCK_TRANSFER_LINE ||--o{ STOCK_MOVEMENT : "salida y entrada"
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `units_of_measure` | `code` (`u`,`g`,`kg`,`ml`,`l`,`pack`), `dimension` (`count`,`mass`,`volume`) | Catálogo global |
| `unit_conversions_global` | `from_unit`, `to_unit`, `factor numeric(18,8)` | **Global**, sin `tenant_id`, sin RLS, solo lectura para la aplicación; gestionada por migración. Solo entre unidades de la misma dimensión |
| `tenant_unit_conversions` | `id`, `tenant_id`, `ingredient_id` (opcional), `from_unit`, `to_unit`, `factor numeric(18,8)` | Tenant, con RLS. `UNIQUE(tenant_id, ingredient_id, from_unit, to_unit)`. Resolución: específica del ingrediente → general del tenant → global. Una conversión del tenant **no puede reemplazar** una global; solo añade las que faltan (p. ej. 1 pack = 12 u de un ingrediente) |
| `ingredients` | `id`, `name`, `sku`, `base_unit`, `purchase_unit`, `min_stock`, `max_stock`, `shelf_life_days`, `last_cost`, `avg_cost`, `is_active` | `UNIQUE(tenant_id, sku)` |
| `warehouses` | `id`, `branch_id`, `name`, `kind` (`central`,`cold`,`bar`,`dry`), `allow_negative` | |
| `stock_balances` | `warehouse_id`, `ingredient_id`, `quantity`, `reserved`, `updated_at`, `version` | `PRIMARY KEY (warehouse_id, ingredient_id)`; `quantity >= 0` salvo `allow_negative` |
| `stock_movements` | `id`, `warehouse_id`, `ingredient_id`, `kind` (`purchase_in`,`sale_out`,`adjustment`,`waste`,`return_in`,`transfer_out`,`transfer_in`,`recipe_correction`,`initial`), `quantity` (con signo), `unit_cost`, `occurred_at`, `source_type`, `source_id`, `reason`, `created_by`, `reverses_movement_id` | **Solo inserción**; `quantity <> 0`; el saldo es la suma |
| `recipes` | `id`, `product_id`, `variant_id`, `yield_qty`, `version_no`, `valid_from`, `is_current` | Una receta vigente por producto/variante; las anteriores se conservan |
| `recipe_ingredients` | `recipe_id`, `ingredient_id`, `quantity`, `unit`, `waste_pct` | Cantidad convertida a la unidad base al calcular |
| `stock_adjustments` | `id`, `warehouse_id`, `branch_id`, `reason`, `counted_by`, `approval_id`, `status`, `idempotency_key` | `UNIQUE(tenant_id, idempotency_key)`; genera movimientos |
| `waste_records` | `id`, `warehouse_id`, `ingredient_id`, `quantity`, `reason` (`expired`,`damaged`,`prep_waste`,`void_after_prep`,`other`), `order_item_id`, `created_by` | |
| `stock_transfers` | `id`, `from_warehouse_id`, `to_warehouse_id`, `from_branch_id`, `to_branch_id`, `status` (`requested`,`in_transit`,`received`,`partially_received`,`cancelled`), `requested_by`, `sent_by`, `sent_at`, `received_by`, `received_at`, `idempotency_key`, `version` | Ambos almacenes del mismo tenant; permisos en ambas sucursales (RN-INV-13). Transiciones condicionadas |
| `stock_transfer_lines` | `id`, `branch_id` (= `from_branch_id`), `transfer_id`, `ingredient_id`, `unit`, `qty_sent`, `qty_received`, `qty_difference` (= recibida − enviada), `unit_cost`, `sent_movement_id`, `received_movement_id`, `difference_adjustment_id` | `qty_sent > 0`; `qty_received >= 0`; `UNIQUE(transfer_id, ingredient_id)`; al enviar crea `transfer_out` en el origen; al recibir crea `transfer_in` en el destino con la cantidad **recibida**; si hay diferencia, crea un `stock_adjustment` (merma o ajuste) que puede requerir aprobación. Lo "en tránsito" es lo enviado y aún no recibido, calculado por consulta |

## 8. Compras y gastos

```mermaid
erDiagram
  SUPPLIER ||--o{ PURCHASE_ORDER : recibe
  PURCHASE_ORDER ||--o{ PURCHASE_ORDER_ITEM : lista
  PURCHASE_ORDER ||--o{ PURCHASE_RECEIPT : "se recibe en"
  PURCHASE_RECEIPT ||--o{ PURCHASE_RECEIPT_ITEM : detalla
  SUPPLIER ||--o{ SUPPLIER_PAYMENT : "se paga con"
  PURCHASE_ORDER ||--o{ SUPPLIER_PAYMENT : "liquida"
  EXPENSE_CATEGORY ||--o{ EXPENSE : clasifica
  EXPENSE ||--o| ATTACHMENT : "respalda"
```

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `suppliers` | `id`, `name`, `tax_id`, `contact`, `phone`, `email`, `address`, `payment_terms_days`, `is_active` | Datos libres; no hay integración |
| `supplier_items` | `supplier_id`, `ingredient_id`, `unit`, `last_price` | |
| `purchase_orders` | `id`, `branch_id`, `supplier_id`, `warehouse_id`, `status` (`draft`,`sent`,`partially_received`,`received`,`cancelled`), `expected_on`, `subtotal`, `discount`, `total`, `currency`, `version` | |
| `purchase_order_items` | `po_id`, `ingredient_id`, `quantity`, `unit`, `unit_price` | |
| `purchase_receipts` | `id`, `branch_id`, `po_id`, `received_by`, `received_at`, `supplier_document_ref`, `notes`, `attachment_id`, `idempotency_key` | `UNIQUE(tenant_id, idempotency_key)` **permanente**; `UNIQUE(tenant_id, po_id, supplier_document_ref) WHERE supplier_document_ref IS NOT NULL` impide registrar dos veces el mismo documento del proveedor aunque cambie la clave; la referencia es del proveedor |
| `purchase_receipt_items` | `receipt_id`, `branch_id`, `po_item_id`, `received_qty`, `rejected_qty`, `reason`, `unit_cost`, `lot`, `expires_on` | `UNIQUE(receipt_id, po_item_id)`; la suma recibida por ítem no supera lo pedido más la tolerancia (con `FOR UPDATE` de la orden); recibir genera `stock_movements(purchase_in)` con `UNIQUE` natural (§ abajo) |
| `supplier_payments` | `id`, `branch_id`, `idempotency_key`, `supplier_id`, `po_id`, `amount`, `method`, `status` (`proposed`,`approved`,`paid`,`rejected`), `proposed_by`, `approved_by`, `paid_by`, `paid_on`, `reference`, `cash_movement_id` | `UNIQUE(tenant_id, idempotency_key)`; **separación de funciones**: `CHECK (approved_by IS NULL OR approved_by <> proposed_by)` y `CHECK (paid_by IS NULL OR paid_by <> approved_by)` (SoD-14); diferente de `payments` (cobros a clientes) |
| `expense_categories` | `id`, `name`, `parent_id` | |
| `expenses` | `id`, `branch_id`, `idempotency_key`, `category_id`, `amount`, `incurred_on`, `description`, `status` (`pending`,`approved`,`paid`,`rejected`), `paid_via` (`petty_cash`,`cash_session`,`bank`,`other`), `cash_movement_id`, `attachment_id`, `created_by`, `approved_by`, `paid_by` | Gasto ≠ compra ≠ retiro de caja. **Registro, aprobación y pago son tres actos**: `CHECK (approved_by IS NULL OR approved_by <> created_by)` y `CHECK (paid_by IS NULL OR paid_by <> approved_by)` salvo bajo el umbral configurado (SoD-14). Editable hasta ser aprobado |

## 9. Clientes, reservas, delivery y fidelización

| Entidad | Campos principales | Restricciones |
|---|---|---|
| `customers` | `id`, `name`, `phone`, `email`, `birth_date` (opcional), `notes`, `marketing_consent`, `consent_at`, `consent_source`, `visits_count`, `spent_total` | `UNIQUE(tenant_id, phone)` si hay teléfono |
| `loyalty_accounts` | `customer_id`, `points`, `tier`, `updated_at` | |
| `loyalty_transactions` | `account_id`, `idempotency_key`, `kind` (`earn`,`redeem`,`adjust`,`expire`), `points`, `order_id`, `created_by` | Solo inserción |
| `reservations` | `id`, `branch_id`, `customer_id`, `party_size`, `starts_at`, `ends_at`, `status` (`pending`,`confirmed`,`seated`,`completed`,`cancelled`,`no_show`), `source` (`staff`,`web`), `notes`, `version` | La mesa se asigna en `reservation_tables` |
| `reservation_tables` | `reservation_id`, `table_id`, `starts_at`, `ends_at`, `is_active` (copia del rango y del estado vigente de la reserva) | `EXCLUDE USING gist (table_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE is_active`. Una reserva puede ocupar varias mesas unidas; cambiar el horario actualiza estas filas en la misma transacción |
| `waitlist_entries` | `branch_id`, `name`, `phone`, `party_size`, `status`, `joined_at`, `seated_at` | |
| `delivery_zones` | `branch_id`, `name`, `polygon` o `rule`, `fee`, `min_order`, `eta_minutes` | |
| `couriers` | `branch_id`, `name`, `phone`, `is_active`, `kind` (`own`) | Solo repartidores propios en v1 |
| `delivery_orders` | `order_id`, `customer_id`, `address`, `reference`, `zone_id`, `fee`, `courier_id`, `status` (`received`,`confirmed`,`preparing`,`ready`,`on_the_way`,`delivered`,`cancelled`), `pickup_time` (para llevar), `eta` | `order_id` único |
| `qr_tokens` | `id`, `branch_id`, `table_id`, `token_hash`, `expires_at`, `revoked_at`, `orders_count` | Token por sesión de mesa |

## 10. Transversales

| Entidad | Campos principales | Notas |
|---|---|---|
| `audit_log` | ver SEGURIDAD §8.2 | Solo `INSERT`; RLS por tenant |
| `outbox_events` | `tenant_id`, `stream_key` (`b:<branch>:<canal>`, `w:<membership>` o `t`), `seq`, `event_id` (UUID; igual en las filas de un mismo evento de dominio), `branch_id`, `entity_type`, `entity_id`, `entity_version`, `event_type`, `payload jsonb` (adaptado al canal), `occurred_at`, `published_at`, `publish_attempts` | **PK `(tenant_id, stream_key, seq)`**. `seq` por **flujo sucursal + canal**, asignado con `tenant_event_counters` dentro de la transacción, sin huecos y en orden de confirmación (TIEMPO_REAL §2.1–2.3). Clase B: solo `published_at` y `publish_attempts` |
| `tenant_event_counters` | `tenant_id`, `stream_key`, `last_seq` | PK `(tenant_id, stream_key)`; se incrementa con `UPDATE … SET last_seq = last_seq + n RETURNING` como **último** bloqueo de la transacción |
| `idempotency_keys` | ver ARQUITECTURA §7.1 | Retención **72 h**; guarda la respuesta repetible. No es la única defensa: las filas de negocio guardan su clave de forma permanente |
| `notifications` | `id`, `tenant_id`, `branch_id`, `membership_id` o `role_code`, `kind`, `title`, `body`, `entity_ref`, `severity`, `read_at`, `expires_at` | Centro de notificaciones (#37) |
| `notification_rules` | `kind`, `channels[]`, `roles[]`, `branch_id` | Canales externos: futuros |
| `currencies` | `code` (PK), `name`, `minor_units` | Global, solo lectura |
| `push_subscriptions` | `membership_id`, `device_id`, `endpoint`, `keys` | Notificación push de la PWA |
| `printers` | `id`, `branch_id`, `name`, `kind` (`browser`,`agent`,`network`), `address`, `paper_width`, `is_active` | |
| `print_routes` | `branch_id`, `document_type` (`receipt`,`pre_bill`,`kitchen_ticket`,`cash_report`), `station_id`, `printer_id`, `copies` | |
| `print_jobs` | `id`, `printer_id`, `document_type`, `entity_id`, `status`, `attempts`, `last_error`, `created_at` | |
| `attachments` | `id`, `tenant_id`, `storage_key`, `mime`, `size`, `sha256`, `uploaded_by`, `entity_type`, `entity_id` | Ruta con `tenant_id` |
| `export_jobs` | `id`, `tenant_id`, `scope`, `status`, `requested_by`, `file_attachment_id`, `expires_at` | Exportación de datos |
| `numbering_sequences` | `branch_id`, `kind`, `series`, `business_date`, `last_value` | Se incrementa con `UPDATE … RETURNING` bajo bloqueo |

## 11. Enumeraciones y estados (resumen)

| Entidad | Estados |
|---|---|
| `subscriptions.status` | `trialing`, `active`, `grace`, `restricted`, `suspended`, `cancelled`, `expired_trial` |
| `orders.lifecycle_status` | `draft`, `open`, `closed`, `cancelled` (`closed` solo con cuenta pagada **y** entrega completada, RN-ORD-16) |
| `orders.payment_status` | `unpaid`, `partially_paid`, `paid`, `partially_refunded`, `refunded` |
| `order_items.service_status` | `unsent`, `sent`, `served`, `voided` |
| `kitchen_ticket_items.status` (preparación) | `pending`, `received`, `preparing`, `ready`, `cancelled` |
| Estado del ticket (derivado, vista) | `new`, `in_progress`, `ready`, `cancelled`; el ticket se archiva con `archived_at` |
| `table_sessions.status` | `open`, `closed`, `cancelled`; "cuenta solicitada" es la marca `bill_requested_at` |
| Estado visible de mesa (derivado) | `available`, `occupied`, `reserved`, `bill_requested`, `needs_cleaning`, `out_of_service`; además la marca "cobrada · entrega pendiente" (RN-ORD-16) |
| `cash_sessions.status` | `open`, `closing`, `closed` |
| `payments.status` | `confirmed`, `voided` |
| `receipts.status` | `issued`, `voided` |
| `reservations.status` | `pending`, `confirmed`, `seated`, `completed`, `cancelled`, `no_show` |
| `purchase_orders.status` | `draft`, `sent`, `partially_received`, `received`, `cancelled` |
| `delivery_orders.status` | `received`, `confirmed`, `preparing`, `ready`, `on_the_way`, `delivered`, `cancelled` |
| `stock_transfers.status` | `requested`, `in_transit`, `partially_received`, `received`, `cancelled` |
| `approvals.status` | `pending`, `approved`, `rejected`, `expired` |
| `provisioning_jobs.status` | `requested`, `db_committed`, `notified`, `completed`, `failed` |
| `receipts.status` | `issued`, `voided` |

El estado de una mesa que ve el mesero **se calcula** a partir de `table_sessions`, `reservations` y `tables.status_override`; no se almacena como un campo editable independiente.

## 12. Restricciones, índices e integridad

| Tema | Definición |
|---|---|
| Unicidad parcial | `table_session_tables(table_id) WHERE is_active`; `cash_sessions(register_id) WHERE status IN (open, closing)`; `subscriptions(tenant_id) WHERE status <> 'cancelled'`; `cash_session_reports(cash_session_id) WHERE kind = 'z'` |
| Exclusión | `reservation_tables` por mesa y rango de tiempo (`btree_gist`) |
| Claves foráneas compuestas | `(tenant_id, parent_id)` en todas las tablas hijas |
| Sin borrado en cascada | `ON DELETE RESTRICT` en datos financieros y de auditoría |
| `CHECK` | Montos no negativos, `quantity > 0`, `min <= max`, `decided_by <> requested_by`, coherencia de totales |
| Índices | `(tenant_id, branch_id, business_date)` en pedidos, pagos y cajas; `(tenant_id, status)` en tickets; `(tenant_id, seq)` en `outbox_events`; `(tenant_id, occurred_at)` en `audit_log`; índice por `lower(name)` o trigramas para búsqueda |
| Particionado (futuro) | `audit_log`, `outbox_events` y `stock_movements` por mes si el volumen lo exige |
| Triggers | Rechazar `UPDATE/DELETE` en tablas de solo inserción; validar transiciones en las de transición controlada (§16); mantener `updated_at`; impedir `tenant_id` distinto al del contexto |
| Totales y conciliación | Recalculados en `services.py` y verificados con `CHECK` o trigger en `orders`; el saldo = `total - paid_total`. Un trabajo de conciliación nocturno compara `paid_total` con los pagos, `stock_balances` con la suma de movimientos y `expected_cash` con sus componentes (ARQUITECTURA §9) |
| Migraciones | Una migración por cambio; toda tabla nueva con RLS y política en la misma migración (ISO-01) |

## 13. Cobertura: flujos → entidades

| Flujo (FLUJOS_OPERATIVOS) | Entidades |
|---|---|
| F1 Alta de tenant | `tenants`, `subscriptions`, `tenant_modules`, `provisioning_jobs`, `tenant_seed_log`, `auth_tokens`, `memberships`, `employee_profiles`, `roles` |
| F2 Cobranza y vencimiento | `subscriptions`, `billing_policies`, `payment_reports`, `subscription_payments`, `grace_extensions` |
| F3 Configuración inicial | `branches`, `tenant_settings`, `payment_methods`, `dining_areas`, `tables`, `printers` |
| F4 Abrir mesa y tomar comanda | `table_sessions`, `orders`, `order_rounds`, `order_items`, `order_item_modifiers`, `product_branch_availability` |
| F5 Cocina | `kitchen_tickets`, `kitchen_ticket_items`, `kitchen_ticket_changes`, `order_events`, `outbox_events` |
| F6 Cobro y división | `payments`, `payment_allocations`, `discount_applications`, `receipts`, `receipt_payments`, `cash_sessions` |
| F7 Anulación y autorización | `item_voids`, `approvals`, `waste_records`, `audit_log` |
| F8 Apertura y cierre de caja | `cash_sessions`, `cash_counts`, `cash_count_lines`, `currency_denominations`, `cash_movements`, `payments`, `refunds`, `cash_session_reports` |
| F9 Inventario y compras | `stock_movements`, `stock_balances`, `recipes`, `purchase_orders`, `purchase_receipts` |
| F10 Reservas | `reservations`, `reservation_tables`, `waitlist_entries`, `table_sessions` |
| F11 Pedido QR | `qr_tokens`, `orders`, `idempotency_keys` |
| F12 Delivery y para llevar | `delivery_orders`, `delivery_zones`, `couriers`, `orders` |
| F13 Conexión inestable | `idempotency_keys`, claves permanentes en filas de negocio, `outbox_events`, `tenant_event_counters` |

## 14. Reservado para el futuro

| Tabla | Propósito | Cuándo |
|---|---|---|
| `fiscal_documents` | Documento fiscal oficial enlazado a un `receipt`; proveedor, estado, identificador oficial, XML/PDF | Con la integración fiscal (O-03). **No se crea en el MVP** |
| `integration_connections` | Credenciales y configuración de integraciones por tenant y país | Con la primera integración (A-13) |
| `brands` | Varias marcas por tenant (A-07) | Si el negocio lo pide |

## 15. Matriz de tablas

Cada tabla declara **explícitamente** sus columnas de aislamiento; nada se hereda. Las listas de campos de las secciones 2–10 no repiten siempre `tenant_id`, `branch_id`, `created_at`, `updated_at` ni la clave `UNIQUE (tenant_id, id)`: **manda esta matriz** (P-30 y MODELO_MULTI_TENANT §3).

Leyenda: *Sí, obligatorio* = columna `NOT NULL`; *Opcional* = columna nula permitida (dato de ámbito tenant que puede acotarse a una sucursal). Para tablas de plataforma, `tenant_id` es una **referencia** sin RLS. *FK compuesta* = clave foránea `(tenant_id[, branch_id], id_padre)` al padre.

| Tabla | Ámbito | `tenant_id` | `branch_id` | RLS | FK compuesta | Rol de BD autorizado | Clase (§16) |
|---|---|---|---|---|---|---|---|
| `auth_tokens` | Plataforma | Opcional (referencia) | No | No | No | `restoos_platform`; app: Solo funciones `auth.*` | B |
| `billing_policies` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `grace_extensions` | Plataforma | Vía suscripción | No | No | No | `restoos_platform`; app: Función `billing.request_grace_extension` | B |
| `identities` | Plataforma | No | No | No | No | `restoos_platform`; app: Solo funciones `auth.*` | B |
| `identity_memberships` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Ninguno (solo `restoos_auth` y su trigger) | B |
| `modules` | Plataforma | No | No | No | No | `restoos_platform`; app: Lectura por vista | F |
| `payment_reports` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Función `billing.report_payment` | B |
| `plan_limits` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `plan_modules` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `plan_prices` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `plans` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `platform_audit_log` | Plataforma | Opcional (referencia) | No | No | No | `restoos_platform` | A |
| `platform_users` | Plataforma | No | No | No | No | `restoos_platform` | F |
| `provisioning_jobs` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform` | B |
| `subscription_payments` | Plataforma | Vía suscripción | No | No | No | `restoos_platform` | B |
| `subscriptions` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Solo `tenant_subscription_view` | B |
| `support_grants` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform` | B |
| `support_tickets` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform` | B |
| `tenant_limit_overrides` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Solo `tenant_subscription_view` | F |
| `tenant_modules` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Solo `tenant_modules_view` | B |
| `tenant_seed_log` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform` | A |
| `tenant_usage_daily` | Plataforma | Sí (referencia) | No | No | No | `restoos_platform`; app: Función `metrics.record_usage` | B |
| `tenants` | Plataforma | Es el `id` | No | No | No | `restoos_platform`; app: Solo `tenant_self_view` | B |
| `currencies` | Global | No | No | No | No | Solo `SELECT` para `restoos_app` y `restoos_platform` | G |
| `currency_denominations` | Global | No | No | No | No | Solo `SELECT` para `restoos_app` y `restoos_platform` | G |
| `permissions` | Global | No | No | No | No | Solo `SELECT` para `restoos_app` y `restoos_platform` | G |
| `unit_conversions_global` | Global | No | No | No | No | Solo `SELECT` para `restoos_app` y `restoos_platform` | G |
| `units_of_measure` | Global | No | No | No | No | Solo `SELECT` para `restoos_app` y `restoos_platform` | G |
| `attachments` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | B |
| `audit_log` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | A |
| `branches` | Tenant | Sí, obligatorio | No (es la sucursal) | Sí | No | `restoos_app` | F |
| `categories` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `combo_items` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `combos` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `customers` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `employee_profiles` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `expense_categories` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `export_jobs` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | B |
| `idempotency_keys` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | A |
| `ingredients` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `loyalty_accounts` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | B |
| `loyalty_transactions` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | A |
| `memberships` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | B |
| `modifier_groups` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `modifiers` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `notification_rules` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | F |
| `notifications` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | B |
| `outbox_events` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | B |
| `payment_methods` | Tenant | Sí, obligatorio | Opcional | Sí | No | `restoos_app` | F |
| `price_rules` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | F |
| `product_modifier_groups` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `product_variants` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `products` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `promotion_targets` | Tenant | Sí, obligatorio | Opcional | Sí | Sí | `restoos_app` | F |
| `promotions` | Tenant | Sí, obligatorio | Opcional | Sí | No | `restoos_app` | F |
| `push_subscriptions` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `recipe_ingredients` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | C |
| `recipes` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | C |
| `role_permissions` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `roles` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `supplier_items` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `suppliers` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `tenant_event_counters` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | B |
| `tenant_settings` | Tenant | Sí, obligatorio | No | Sí | No | `restoos_app` | F |
| `tenant_unit_conversions` | Tenant | Sí, obligatorio | No | Sí | Sí | `restoos_app` | F |
| `approvals` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `auth_sessions` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `branch_settings` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `business_hours` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `cash_count_lines` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `cash_counts` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `cash_movements` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `cash_registers` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `cash_session_reports` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `cash_sessions` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `catalog_snapshot_lines` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `catalog_snapshots` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `couriers` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `delivery_orders` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `delivery_zones` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `devices` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `dining_areas` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `discount_applications` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `expenses` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `item_voids` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `kitchen_stations` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `kitchen_ticket_changes` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `kitchen_ticket_items` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `kitchen_tickets` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `membership_branch_roles` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `numbering_sequences` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `order_events` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `order_item_modifiers` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `order_items` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `order_rounds` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `orders` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `payment_allocations` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `payments` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `print_jobs` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `print_routes` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `printers` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `product_branch_availability` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `product_branch_stations` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `purchase_order_items` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `purchase_orders` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `purchase_receipt_items` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `purchase_receipts` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `qr_tokens` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `receipt_payments` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `receipts` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `refunds` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `reservation_tables` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `reservations` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `shifts` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `stock_adjustments` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | C |
| `stock_balances` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `stock_movements` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |
| `stock_transfer_lines` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `stock_transfers` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `supplier_payments` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `table_session_tables` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `table_sessions` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `tables` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `waitlist_entries` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | B |
| `warehouses` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | F |
| `waste_records` | Sucursal | Sí, obligatorio | Sí, obligatorio | Sí | Sí | `restoos_app` | A |

**Totales:** 126 tablas: 23 de plataforma, 5 globales, 37 de tenant y 61 de sucursal.

Notas:

- `memberships`, `roles` y demás tablas tenant sin `branch_id` pueden consultarse desde cualquier sucursal; el filtro por sucursal de los usuarios se aplica en los *selectors* (RB-3).
- `stock_transfers` lleva `from_branch_id` y `to_branch_id`; sus líneas llevan `branch_id` igual a la sucursal de origen.
- `audit_log`, `outbox_events`, `notifications` y `notification_rules` aceptan `branch_id` nulo para eventos de nivel tenant.
- `branches.tenant_id` es la raíz de la clave compuesta de toda tabla de sucursal.

## 16. Integridad por tabla

Declarar un registro "inmutable" no basta. Cada tabla pertenece a **una clase** y cada clase se hace cumplir con mecanismos concretos en PostgreSQL y en Django (P-10).

| Clase | Operaciones permitidas | PostgreSQL | Django |
|---|---|---|---|
| **A. Solo inserción** (sin `UPDATE` ni `DELETE`, ni siquiera para el propietario de la tabla) | `INSERT`, `SELECT` | `REVOKE UPDATE, DELETE`; sin políticas RLS de `UPDATE`/`DELETE`; trigger `BEFORE UPDATE OR DELETE` que lanza excepción | `AppendOnlyModel`: `save()` de un registro existente y `delete()` lanzan error; `QuerySet` sin `update()`, `delete()`, `bulk_update()`; administración de solo lectura |
| **B. Transición controlada** | `INSERT`, `SELECT`, `UPDATE` solo de las columnas de estado o finalización | `GRANT UPDATE (columnas)`; trigger que valida `OLD → NEW` contra la tabla `allowed_transitions`; sin `DELETE` | `StatefulModel` con `transition_to()` que verifica y usa `UPDATE … WHERE status = <anterior>`; `save()` completo prohibido |
| **C. Editable hasta finalizar** | `UPDATE` (y `DELETE` de borradores sin efectos) mientras el registro no esté finalizado; luego pasa a clase B o A | Trigger que rechaza cambios cuando `finalized_at IS NOT NULL` o el estado es posterior a borrador; `DELETE` solo en borrador | `DraftModel`: `finalize()` marca y bloquea; las vistas rechazan edición posterior |
| **D. Corrección compensatoria** (atributo de A, B o C, columna *Corrección*) | La corrección es **otro registro** que referencia al original | Clave `reverses_*_id` o `void_*`; restricciones para que el inverso no exceda al original | Servicios `reverse_*()`; no existe operación de edición |
| **F. Configuración con auditoría** | `INSERT`, `UPDATE` y desactivación; sin `DELETE` de lo que ya se usó | Claves foráneas `RESTRICT`; `is_active` | Cada cambio genera `audit_log` con campos permitidos (SEGURIDAD §8.5) |
| **G. Global de solo lectura** | `SELECT` | Solo `restoos_owner` escribe (migraciones) | Modelos no gestionados por la aplicación |

### Tablas por clase

**A solo inserción**: `platform_audit_log`, `tenant_seed_log`, `audit_log`, `idempotency_keys`, `loyalty_transactions`, `cash_movements`, `cash_session_reports`, `catalog_snapshot_lines`, `catalog_snapshots`, `item_voids`, `order_events`, `order_rounds`, `payment_allocations`, `purchase_receipt_items`, `purchase_receipts`, `receipt_payments`, `refunds`, `stock_movements`, `waste_records`.

**B transición controlada**: `auth_tokens`, `grace_extensions`, `identities`, `identity_memberships`, `payment_reports`, `provisioning_jobs`, `subscription_payments`, `subscriptions`, `support_grants`, `support_tickets`, `tenant_modules`, `tenant_usage_daily`, `tenants`, `attachments`, `export_jobs`, `loyalty_accounts`, `memberships`, `notifications`, `outbox_events`, `tenant_event_counters`, `approvals`, `auth_sessions`, `cash_sessions`, `delivery_orders`, `devices`, `kitchen_ticket_changes`, `kitchen_ticket_items`, `kitchen_tickets`, `numbering_sequences`, `orders`, `payments`, `print_jobs`, `qr_tokens`, `receipts`, `reservation_tables`, `reservations`, `shifts`, `stock_balances`, `stock_transfer_lines`, `stock_transfers`, `supplier_payments`, `table_session_tables`, `table_sessions`, `waitlist_entries`.

**C editable hasta finalizar**: `recipe_ingredients`, `recipes`, `cash_count_lines`, `cash_counts`, `discount_applications`, `expenses`, `order_item_modifiers`, `order_items`, `purchase_order_items`, `purchase_orders`, `stock_adjustments`.

**F configuración con auditoría**: `billing_policies`, `modules`, `plan_limits`, `plan_modules`, `plan_prices`, `plans`, `platform_users`, `tenant_limit_overrides`, `branches`, `categories`, `combo_items`, `combos`, `customers`, `employee_profiles`, `expense_categories`, `ingredients`, `modifier_groups`, `modifiers`, `notification_rules`, `payment_methods`, `price_rules`, `product_modifier_groups`, `product_variants`, `products`, `promotion_targets`, `promotions`, `push_subscriptions`, `role_permissions`, `roles`, `supplier_items`, `suppliers`, `tenant_settings`, `tenant_unit_conversions`, `branch_settings`, `business_hours`, `cash_registers`, `couriers`, `delivery_zones`, `dining_areas`, `kitchen_stations`, `membership_branch_roles`, `print_routes`, `printers`, `product_branch_availability`, `product_branch_stations`, `tables`, `warehouses`.

**G global de solo lectura**: `currencies`, `currency_denominations`, `permissions`, `unit_conversions_global`, `units_of_measure`.

### Correcciones por movimiento compensatorio

| Tabla | Cómo se corrige |
|---|---|
| `plan_prices` | Nueva fila con `valid_from` |
| `subscription_payments` | Anulación con motivo; no se edita el importe |
| `attachments` | Se desactiva; no se borra el archivo registrado |
| `loyalty_transactions` | Movimiento de ajuste |
| `memberships` | Desactivar (`status`); no se borra |
| `price_rules` | Nueva regla con vigencia |
| `recipe_ingredients` | Nueva versión de la receta |
| `recipes` | Nueva versión (`version_no`) |
| `auth_sessions` | Revocar (`revoked_at`) |
| `cash_counts` | Nuevo conteo si se detecta error antes de finalizar |
| `cash_movements` | Movimiento `adjustment` con referencia |
| `cash_session_reports` | Nuevo reporte; el Z es único |
| `cash_sessions` | Corrección en la sesión vigente con referencia |
| `catalog_snapshot_lines` | Nueva versión |
| `catalog_snapshots` | Nueva versión |
| `devices` | Revocar (`revoked_at`) |
| `discount_applications` | Descuento nuevo o reverso |
| `expenses` | Reverso con motivo (editable hasta ser aprobado) |
| `order_item_modifiers` | Anulación del ítem |
| `order_items` | Anulación (`item_voids`) tras el envío |
| `orders` | Anulación y reembolso; no se edita el total tras el cobro |
| `payment_allocations` | Se ignoran las de pagos anulados |
| `payments` | Anulación (`voided`) o reembolso |
| `purchase_orders` | Cancelación con motivo |
| `purchase_receipt_items` | Ajuste de inventario |
| `purchase_receipts` | Ajuste de inventario |
| `qr_tokens` | Revocar |
| `receipts` | Anulación (`voided`) con motivo |
| `stock_adjustments` | Nuevo ajuste |
| `stock_balances` | Se recalcula desde `stock_movements` |
| `stock_movements` | Movimiento inverso (`reverses_movement_id`) |
| `stock_transfer_lines` | Ajuste por diferencia |
| `stock_transfers` | Ajuste por diferencia |
| `supplier_payments` | Rechazo o contrapartida registrada |

### Columnas actualizables en las tablas de transición controlada (principales)

| Tabla | Columnas con `UPDATE` | Transiciones |
|---|---|---|
| `orders` | `lifecycle_status`, `payment_status`, `paid_total`, totales hasta el primer pago, `split_mode`, `closed_at`, `version` | `draft→open→closed`, `open→cancelled`; `payment_status` solo por servicios de pago |
| `order_items` | `service_status`, `consumption_status`, `round_id`, `voided_reason`, `version` (cantidad y modificadores solo mientras `unsent`) | `unsent→sent→served`; `unsent|sent→voided` |
| `kitchen_ticket_items` | `status`, marcas de tiempo, `changed_by`, `version` | `pending→received→preparing→ready`; `→cancelled` |
| `table_sessions` | `status`, `bill_requested_at`, `assigned_membership_id`, `closed_at`, `cleaning_status`, `version` | `open→closed|cancelled` |
| `cash_sessions` | `status`, `closing_count_id`, `counted_cash`, `expected_cash`, `difference`, `difference_approval_id`, `closed_*`, `version` | `open→closing→closed`; `closing→open` |
| `payments` | `status`, `voided_by`, `void_reason` | `confirmed→voided` |
| `receipts` | `status`, `void_reason`, `print_count`, `last_printed_at` | `issued→voided` |
| `approvals` | `status`, `decided_by`, `decided_at` | `pending→approved|rejected|expired` |
| `subscriptions` | `status`, fechas del periodo, `grace_until`, `version` | Máquina de MODELO_NEGOCIO §5 |
| `outbox_events` | `published_at`, `publish_attempts` | Solo esas columnas |
| `stock_balances` | `quantity`, `reserved`, `version` | Solo desde servicios de stock, en la misma transacción que un `stock_movements` |

### Pruebas

1. Para cada tabla de clase A, con el rol `restoos_app`, `UPDATE` y `DELETE` en SQL puro fallan.
2. Para cada tabla de clase B, una actualización de una columna no permitida y una transición no permitida fallan.
3. Para clase C, la edición tras finalizar falla.
4. Una prueba recorre `information_schema` y falla si una tabla no figura en la matriz de §15 con su clase.
