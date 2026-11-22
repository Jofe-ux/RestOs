# Arquitectura técnica

Stack aprobado (A-02): React + Vite + TypeScript + Tailwind · Python + Django + Django REST Framework · PostgreSQL · Redis · Django Channels (WebSockets) · Celery · PWA. Arquitectura: **monolito modular** (A-03), sin microservicios.

## 1. Principios

1. Un solo repositorio, un solo backend desplegable, módulos con límites estrictos.
2. El aislamiento por tenant se resuelve en la base de datos (RLS) y se refuerza en la aplicación (MODELO_MULTI_TENANT).
3. Las operaciones críticas son transaccionales, idempotentes y concurrentes-seguras (§7).
4. El tiempo real **nunca** es la fuente de verdad: la fuente es PostgreSQL; el WebSocket notifica cambios (TIEMPO_REAL).
5. Todo lo externo (fiscal, pagos, delivery, mensajería, impresión) está detrás de un puerto; nada se integra en el núcleo (A-13).
6. Lo no decidido se parametriza, no se codifica (O-xx).

## 2. Vista de contenedores

```mermaid
flowchart LR
  subgraph Cliente
    PWA[PWA React<br/>Mesero · Caja · Admin · KDS · Superadmin]
    QR[Menú QR público]
    AG[Agente local de impresión<br/>opcional]
  end
  subgraph Backend[Monolito modular Django]
    API[API REST<br/>DRF + OpenAPI]
    WS[ASGI WebSocket<br/>Channels]
    CEL[Workers Celery<br/>+ Beat]
  end
  PG[(PostgreSQL<br/>RLS)]
  RD[(Redis<br/>sesiones · channel layer · broker · caché)]
  FS[(Almacenamiento de archivos<br/>compatible S3)]
  PWA -->|HTTPS| API
  QR -->|HTTPS| API
  PWA -->|WSS| WS
  AG -->|HTTPS local| PWA
  API --> PG
  WS --> PG
  CEL --> PG
  API --> RD
  WS --> RD
  CEL --> RD
  API --> FS
  CEL -->|futuro| EXT[Integraciones externas<br/>puertos]
```

| Contenedor | Tecnología | Responsabilidad |
|---|---|---|
| `web` | Django + DRF bajo ASGI | API REST, documentación, administración técnica |
| `ws` | Django Channels bajo ASGI | Conexiones WebSocket |
| `worker` | Celery | Tareas asíncronas |
| `beat` | Celery Beat | Programación (vencimientos, recordatorios, limpieza) |
| `pgbouncer` | PgBouncer en modo transacción | Pool de conexiones |
| `postgres` | PostgreSQL | Datos |
| `redis` | Redis | Sesiones, channel layer, broker y caché |
| `frontend` | Archivos estáticos Vite | PWA y *service worker* |

`web` y `ws` pueden ser el mismo proceso ASGI al inicio y separarse en réplicas distintas cuando haga falta (§14).

## 3. Monolito modular: apps y límites

Cada módulo de producto es una app Django con la misma estructura interna:

```
apps/<modulo>/
  models.py       # entidades (TenantModel)
  services.py     # casos de uso; ÚNICA entrada pública para otras apps
  selectors.py    # lecturas complejas
  events.py       # eventos de dominio que publica la app
  api/            # serializers, views, urls (DRF)
  consumers.py    # solo si el módulo emite o recibe tiempo real
  tasks.py        # Celery
  permissions.py  # permisos del módulo
  tests/
```

```mermaid
flowchart TD
  core[core: auth, rbac, branches, settings, audit]
  floor[floor]
  menu[menu]
  orders[orders]
  kds[kds]
  pos[pos]
  inventory[inventory]
  purchasing[purchasing]
  expenses[expenses]
  reservations[reservations]
  crm[crm]
  qr[qr_menu]
  delivery[delivery]
  reports[reports]
  platform[platform_*: planes, suscripciones, tenants]
  rt[realtime: outbox y publicación]
  floor --> core
  menu --> core
  orders --> floor
  orders --> menu
  kds --> orders
  pos --> orders
  inventory --> menu
  purchasing --> inventory
  expenses --> core
  reservations --> floor
  crm --> core
  qr --> orders
  delivery --> orders
  reports --> pos
  reports --> expenses
  reports --> inventory
  orders --> rt
  kds --> rt
  pos --> rt
  platform --> core
```

Reglas (se verifican con `import-linter`, P-15):

1. Una app solo importa de otra su `services`, `selectors` o `events`; nunca sus modelos ni serializers.
2. Los acoplamientos de lectura entre módulos se hacen por identificadores (`product_id`) y *selectors*; no hay claves foráneas hacia módulos opcionales.
3. **Eventos de dominio con dos vías (P-31).** (a) Los efectos críticos entre módulos —descontar stock, crear tickets— se ejecutan por **manejadores síncronos dentro de la misma transacción** del servicio que emite el evento (`events.py` de la app origen, registro en la app destino). Si el manejador falla, la operación completa se revierte, salvo que la regla de negocio indique degradar (p. ej. receta ausente: se marca `consumption_status = skipped` y se alerta, RN-INV-2). (b) La difusión a clientes y notificaciones usa el **outbox** (§7.4). Si `inventory` no está activo para el tenant, su manejador no se registra. Ninguna app importa los modelos de otra.
4. Un módulo desactivado en el plan no registra rutas ni suscripciones de eventos para ese tenant (RN-MOD).
5. Las apps de plataforma (`platform_*`) no importan apps de tenant, y viceversa.

Apps de soporte transversal: `audit` (bitácora), `notifications`, `printing`, `files`, `idempotency`, `realtime`.

## 4. Backend

| Aspecto | Decisión |
|---|---|
| Versión | Python 3.12 o superior; Django LTS vigente; DRF |
| API | REST bajo `/api/v1/`; recursos en plural; JSON; paginación por cursor en listas grandes |
| Documentación | `drf-spectacular` genera OpenAPI 3; el cliente TypeScript se genera desde el esquema (P-11) |
| Errores | Formato único `{code, message, details, request_id}`; `code` estable para el frontend |
| Versionado | Compatibilidad hacia atrás dentro de `v1`; cambios incompatibles en `v2` |
| Validación | Serializers DRF + validación de dominio en `services.py`; nunca confiar en el cliente |
| Capas | `view → serializer → service → model`. Las vistas no contienen reglas de negocio |
| Permisos | Clase `HasPermission("orders.order.create")` por vista y por acción (SEGURIDAD §3) |
| Operaciones y suscripción | Cada vista declara su clase `@op_class('read' \| 'export' \| 'settle' \| 'admin' \| 'create')` (P-29). El middleware compara la clase con el estado de la suscripción (RN-SUB-6): en `restricted` y `suspended` solo se rechazan las `create`. Una prueba falla si una vista de escritura no declara clase |
| Transacciones en ASGI | `ATOMIC_REQUESTS` no cubre consumidores WebSocket ni vistas asíncronas: se usa el gestor `tenant_transaction(tenant_id)` que abre la transacción y fija `app.tenant_id`; ninguna consulta de negocio se ejecuta fuera de él |
| Transacciones | `ATOMIC_REQUESTS = True`; servicios críticos usan `transaction.atomic()` explícito y `select_for_update` |
| Configuración | Variables de entorno; sin secretos en el repositorio |
| Tiempo | Todo en UTC (`timestamptz`); presentación en la zona del tenant (`America/La_Paz` por defecto) |
| Dinero | `Decimal(14,2)`; la moneda es del tenant (A-04, P-09) |

## 5. Frontend y PWA

| Aspecto | Decisión |
|---|---|
| Base | React + Vite + TypeScript estricto + Tailwind con los tokens de `DESIGN.md` |
| Estructura | Un único proyecto con tres *shells*: restaurante, superadmin y público (QR). Código por módulo en `src/modules/<modulo>` |
| Estado de servidor | TanStack Query; la caché se invalida con eventos de tiempo real |
| Estado local | Contexto y estado local; sin librería global salvo necesidad |
| Enrutamiento | React Router con *lazy loading* por módulo; las rutas de un módulo no contratado no se registran |
| i18n | `react-i18next`; cadenas en `es`; sin texto fijo en componentes; formateo de moneda y fecha con `Intl` según tenant (A-10) |
| PWA | `vite-plugin-pwa` (Workbox): precaché del shell, *runtime cache* de menú y mesas, cola de mutaciones para reintento |
| Responsive | Escritorio, tablet (objetivo táctil 44 px), móvil, pantalla de cocina (modo quiosco sin shell) |
| Accesibilidad | Contraste AA, foco visible, no depender solo del color para estados |
| Cliente WebSocket | Un único socket por pestaña; reconexión exponencial con *jitter*; reanudación por cursor (TIEMPO_REAL §6) |
| Marca | `brand.ts` centraliza nombre y logo (A-15) |

Componentes compartidos derivados de los 50 diseños: `Shell`, `Sidebar` agrupado, `PageHeader`, `StatCard`, `StatusChip`, `DataTable`, `PinPad`, `ApprovalDialog`, `TicketCard`, `ConnectivityBanner`. Los diseños son la referencia, no código a copiar: el HTML de Stitch usa Tailwind por CDN y no se reutiliza.

## 6. Autenticación y autorización (visión técnica)

Detalle completo en SEGURIDAD §2–3. Resumen:

- Sesiones del servidor en Redis; cookie `HttpOnly`, `Secure`, `SameSite=Lax`; CSRF para peticiones de escritura (P-01).
- Dos identidades separadas: `platform_users` y `identities` (credenciales globales mínimas) con `memberships` por tenant; los datos personales viven en `employee_profiles` (MODELO_MULTI_TENANT §9.1).
- Terminales de sala: dispositivo vinculado por el administrador + PIN por empleado; emite una sesión corta y revocable.
- Autorización por permiso `modulo.recurso.accion`, con alcance por sucursal. Permisos de autorización (`*.authorize`) piden además **PIN de supervisor**, que se verifica en el servidor.

## 7. Operaciones transaccionales, idempotencia y concurrencia

### 7.1 Idempotencia (P-05 revisada)

| Elemento | Detalle |
|---|---|
| Clave | UUID generado en el cliente **por intención** (no por reintento) en la cabecera `Idempotency-Key` |
| Almacenamiento temporal | `idempotency_keys(tenant_id, key, scope, request_hash, status, response_code, response_body, created_at)` con `UNIQUE(tenant_id, scope, key)`; **retención 72 h** |
| Almacenamiento permanente | En operaciones de dinero, pedido y stock la clave **también se guarda en la fila de negocio** con `UNIQUE (tenant_id, idempotency_key)`: `payments`, `order_rounds`, `orders`, `cash_sessions` (apertura y cierre), `refunds`, `stock_adjustments`, `stock_transfers`. Así, aunque la tabla temporal se purgue, un reintento tardío **no puede duplicar** el efecto |
| Algoritmo | Dentro de la misma transacción: insertar la clave (`ON CONFLICT DO NOTHING`). Si ya existía y el hash coincide, devolver la respuesta guardada o, si ya no está, la del recurso existente; si el hash difiere, `422 idempotency_key_reuse` |
| Compatibilidad con la cola offline | La cola de la PWA caduca a las **12 h** (O-21) y la retención es de 72 h: `retención ≥ caducidad + 24 h de margen de reloj y de reintento`. Una operación cuya antigüedad estimada supere la caducidad se rechaza con `410 expired_operation` y exige crear una intención nueva |
| Operaciones obligatorias | Crear pedido, enviar ronda, registrar pago, abrir y cerrar caja, reembolso, ajuste y transferencia de stock, recepción de compra, aprobación de pago de suscripción |
| Cliente | La clave se guarda con la acción en la cola local; un reintento reutiliza la misma clave. Una acción editada por el usuario antes de enviarse recibe una clave nueva |
| Tareas Celery | Cada tarea usa una clave natural (`order_id`, `period`, `event_id`); la ventana total de reintentos de una tarea es menor que la retención |

### 7.2 Concurrencia (P-06)

| Recurso | Riesgo | Mecanismo |
|---|---|---|
| Abrir una mesa | Dos meseros la abren a la vez, o una mesa unida a otra sesión | `UNIQUE (table_id) WHERE is_active` en `table_session_tables` (cubre mesas unidas); el segundo recibe `409 table_already_open` con el responsable actual |
| Editar un pedido | Dos usuarios modifican el mismo pedido | Campo `version`; `PATCH` con `If-Match: <version>`; `409` si no coincide, con el estado actual |
| Enviar a cocina | Doble clic o reintento | Idempotency-Key + `UNIQUE (order_id, round_no)` |
| Pagar una cuenta | Cobro doble o sobrepago | `SELECT … FOR UPDATE` del pedido; se recalcula el saldo dentro de la transacción; `Idempotency-Key` |
| Abrir caja | Dos sesiones en la misma caja | `UNIQUE (cash_register_id) WHERE status = 'open'` |
| Cerrar caja | Pagos que llegan durante el cierre | `FOR UPDATE` de `cash_sessions`; estado `closing` rechaza pagos nuevos en esa caja |
| Stock | Dos ventas descuentan el mismo saldo | `UPDATE stock_balances SET qty = qty + :delta WHERE …` atómico y fila de `stock_movements` en la misma transacción; el orden de bloqueo es siempre el mismo (ingrediente ascendente) para evitar *deadlocks* |
| Estado de ticket en cocina | Varias pantallas cambian un ítem | Transición válida desde el estado anterior (`UPDATE … WHERE status = 'preparing'`); filas afectadas = 0 → conflicto |
| Reservas | Dos clientes la misma mesa y hora | Restricción de exclusión en `reservation_tables`: `EXCLUDE USING gist (table_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE is_active` |
| Numeración de pedidos y comprobantes | Dos operaciones obtienen el mismo número | `numbering_sequences`: `UPDATE … SET last_value = last_value + 1 RETURNING` dentro de la transacción; `UNIQUE` sobre el número |
| Aprobaciones | Dos supervisores deciden a la vez | `UPDATE approvals SET status = … WHERE id = … AND status = 'pending'`; filas afectadas = 0 → `409` |
| Verificar un pago de suscripción | Se verifica dos veces el mismo reporte | `FOR UPDATE` de `payment_reports` y de `subscriptions`; el reporte resuelto no se vuelve a procesar |
| Transferencia de stock | Recepción duplicada | Transición condicionada `in_transit → received` con `UPDATE … WHERE status = 'in_transit'` |

### 7.3 Orden de bloqueo

Para evitar interbloqueos, los servicios toman bloqueos siempre en este orden y **nunca** al revés:

1. `numbering_sequences` (solo al crear un pedido o un comprobante)
2. `table_session_tables` / `table_sessions`
3. `orders`
4. `cash_sessions`
5. `stock_balances` (por ingrediente ascendente, almacén ascendente)
6. Otras filas
7. `tenant_event_counters` (**siempre el último**; si la transacción necesita varios, en orden binario ascendente de `stream_key`, TIEMPO_REAL §2.3)

Está documentado en cada servicio y se prueba con pruebas concurrentes que ejecutan pares de operaciones en distinto orden.

### 7.4 Eventos de dominio y outbox

| Vía | Para qué | Cómo |
|---|---|---|
| Síncrona, en la transacción | Efectos críticos entre módulos (stock, tickets, totales) | Manejadores registrados que se ejecutan antes del `COMMIT` |
| Outbox | Difundir cambios a clientes, notificaciones, integraciones futuras | Se escriben en `outbox_events` con `seq` por flujo (TIEMPO_REAL §2.1) y se publican después del `COMMIT` |

El `seq` se asigna al **final** de la transacción con el contador de `tenant_event_counters`, que es el último bloqueo (§7.3). Así no hay eventos de transacciones revertidas, ni cambios sin evento, ni `seq` fuera de orden de confirmación. La difusión por Redis es opcional para la corrección: la fuente de reanudación es PostgreSQL.

## 8. Tiempo real

Django Channels sobre Redis como *channel layer*. Eventos con `event_id`, `entity`, `version` y `occurred_at`. Entrega al menos una vez; deduplicación y reordenamiento en el cliente; reanudación por cursor. Especificación completa en [TIEMPO_REAL.md](TIEMPO_REAL.md).

## 9. Procesamiento asíncrono (Celery, P-12)

| Cola | Uso | Ejemplos |
|---|---|---|
| `critical` | Baja latencia | Despacho del outbox (si no se hace en línea), notificaciones sonoras |
| `default` | Normal | Correos, recálculo de saldos, adjuntos |
| `batch` | Pesadas | Exportaciones, reportes, cierre de periodos |
| `platform` | Plataforma | Vencimientos, avisos, recordatorios de cobranza |

Reglas:

1. Cada tarea es **idempotente** y lleva una clave natural (`order_id`, `period`) para no duplicar efectos.
2. `tenant_id` viaja en las cabeceras y fija el contexto RLS (MODELO_MULTI_TENANT §7).
3. Reintentos con retroceso exponencial y límite; tras agotarlos, la tarea queda en estado `failed` y genera una alerta (no se pierde en silencio).
4. Tareas programadas con Beat: evaluar vencimientos (cada hora, convergente), limpiar claves de idempotencia, expirar tokens QR, recordatorios de reservas, alertas de stock mínimo, cierre de sesiones inactivas.
5. Ninguna operación crítica de caja depende de una tarea asíncrona para completarse.
6. **Conciliación de invariantes** (nocturna, por tenant, con `restoos_app`): `orders.paid_total` contra los pagos confirmados; `stock_balances` contra la suma de `stock_movements`; `expected_cash` contra sus componentes; `outbox_events` sin huecos de `seq`; tickets sin ítems. Una discrepancia genera una alerta y una tarea de revisión; **nunca corrige en silencio**.
7. Las tareas de plataforma usan solo tablas de plataforma; cuando necesitan datos de un tenant, encolan una subtarea de tenant (MODELO_MULTI_TENANT §7).

## 10. Integraciones y puertos (A-13, A-06)

| Puerto (interfaz) | Estado en v1 | Notas |
|---|---|---|
| `FiscalProvider` (`issue`, `void`, `status`) | Sin implementación | Cuando exista, `receipts` podrán enlazar un `fiscal_documents` (tabla futura). No se muestran controles fiscales en la interfaz |
| `PaymentGateway` (cobro SaaS y cobro a clientes) | Sin implementación | Hoy: registro manual |
| `MessagingChannel` (correo, push, SMS, WhatsApp) | Correo y push web: por decidir (O-08) | Notificación interna y sonora sí |
| `DeliveryChannel` | Sin implementación | Solo pedidos propios |
| `AccountingExport` | Exportación a CSV/Excel | Sin conectores |
| `PrinterDriver` | Navegador y agente local opcional | §11 |

Cada puerto tiene su interfaz, un adaptador `NullAdapter` y pruebas de contrato. Un tenant puede activar una integración solo si el plan lo permite y existe configuración válida. Las integraciones **no son iguales en todos los países**: la configuración se asocia al país del tenant.

## 11. Impresión

| Opción | Cómo funciona | Limitación |
|---|---|---|
| Navegador (`window.print`) con CSS térmico | Diálogo del navegador | Pide confirmación salvo configuración del navegador (quiosco) |
| Agente local (servicio en el equipo de caja) | Recibe trabajos `PrintJob` por HTTPS local y envía ESC/POS | Requiere instalar y mantener el agente |
| Impresión de red directa (IP) | El agente abre el socket de la impresora | Requiere red estable y el mismo segmento |

`printers`, `print_routes` (documento → estación → impresora) y `print_jobs` (estado, reintentos) se modelan desde el inicio. **No se asume** que todas las impresoras soportan impresión automática. El comprobante interno siempre puede mostrarse en pantalla o descargarse en PDF.

## 12. Infraestructura y despliegue

Sin proveedor definido (O-01, A-09). El diseño es portable:

| Componente | Requisito | Observaciones |
|---|---|---|
| Cómputo | Contenedores (Docker) | `web/ws`, `worker`, `beat` |
| PostgreSQL | Versión estable vigente, extensiones `btree_gist`, `pgcrypto`, `pg_trgm` | Respaldos con recuperación a un punto en el tiempo |
| Redis | Una instancia con persistencia | Separar bases lógicas: sesiones, channel layer, broker, caché |
| Archivos | Compatible con S3 | Enlaces temporales firmados |
| Red | TLS en el borde, WSS | Sin compartir secretos entre entornos |
| Regiones a evaluar | São Paulo (cercanía) u otras | Criterios: latencia desde Bolivia, disponibilidad de PostgreSQL gestionado, Redis, almacenamiento, costo |
| Entornos | local, pruebas, staging, producción | Datos de producción nunca en entornos inferiores |
| PgBouncer | **Orden de validación (aprobado):** (1) primero Django + RLS **directos contra PostgreSQL** (sin pooler) hasta que ISO-01…ISO-29 pasen; (2) después se añade PgBouncer en modo transacción y se **repite la suite** (en especial ISO-12). No se declara compatible hasta que ambas pasen. Modo transacción | Django con `DISABLE_SERVER_SIDE_CURSORS = True`, sin `SET` de sesión, sin `LISTEN/NOTIFY` ni bloqueos consultivos de sesión (solo `xact`); el contexto de tenant se fija con `set_config(…, true)` por transacción |
| Roles de BD | Ver MODELO_MULTI_TENANT §4 | Dos alias de Django (`default`, `platform`); credenciales y redes distintas |
| CI/CD | Lint, pruebas, aislamiento RLS, `import-linter`, esquema OpenAPI, construcción de imágenes | El despliegue se bloquea si falla ISO-01…ISO-29 |

## 13. Observabilidad y operación

- Logs estructurados (JSON) con `request_id`, `tenant_id`, `membership_id`, `branch_id`; sin datos personales ni secretos.
- Métricas: latencia por endpoint, errores, conexiones WebSocket, retraso del outbox, cola de Celery, conexiones a la BD.
- Alertas: eventos pendientes de despacho, tareas fallidas, saturación de conexiones, errores 5xx.
- `health/live` y `health/ready` (BD, Redis).
- Seguimiento de errores con una herramienta compatible (por decidir, O-01).

## 14. Rendimiento y escalado (objetivos de v1)

Objetivos internos y realistas para el piloto; **no son compromisos contractuales** (O-15).

| Indicador | Objetivo v1 |
|---|---|
| Latencia p95 de lecturas de mesas y menú | < 300 ms |
| Latencia p95 de escritura de pedido | < 500 ms |
| Propagación de un evento de pedido a la pantalla de cocina (misma región) | < 1 s |
| Disponibilidad mensual objetivo interno | 99,5 % |
| RPO (pérdida máxima de datos) | ≤ 15 minutos |
| RTO (tiempo de recuperación) | ≤ 4 horas |
| Capacidad de referencia | 50 tenants activos, 150 sucursales, 500 conexiones WebSocket simultáneas, pico de 20 pedidos/min por sucursal |

Escalado: primero vertical; luego réplicas de `web`/`ws`/`worker`; PgBouncer; réplicas de lectura para reportes; mover `reports` a su propia réplica. Separar un módulo en servicio solo si una métrica real lo justifica.

## 15. Pruebas

| Nivel | Contenido | Herramienta |
|---|---|---|
| Unitarias | Reglas de dominio (cálculo de totales, divisiones de cuenta, conversiones de unidad) | pytest |
| Integración | Servicios con PostgreSQL real y RLS activa | pytest-django |
| Aislamiento | ISO-01…ISO-29 | pytest, suite dedicada |
| Integridad de tablas | Clases A/B/C de MODELO_DATOS §16 con SQL puro como `restoos_app` | pytest |
| Permisos | Matriz generada del catálogo: rol × endpoint, rol × menú, rol × canal WebSocket | pytest |
| Tiempo real y outbox | AC-RT-11…15 (orden de confirmación, Redis caído, huecos) | pytest + hilos |
| Concurrencia | Mesa doble, pago doble, stock, cierre de caja con pagos en vuelo | pytest + hilos/procesos |
| API (contrato) | Esquema OpenAPI estable; ISO-06 generado desde el esquema | schemathesis |
| Tiempo real | Reconexión, duplicados, desorden, permisos de canal | pytest-asyncio + cliente WS |
| E2E | Flujos operativos del documento FLUJOS_OPERATIVOS | Playwright (escritorio, tablet, móvil) |
| Carga | Pico de comandas y WebSocket | k6 o Locust |
| Seguridad | SAST, dependencias, ZAP en staging | Herramientas estándar |
| Accesibilidad | Reglas AA automáticas | axe |

Plan de pruebas por fase en [ROADMAP.md](ROADMAP.md).
