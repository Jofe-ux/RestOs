# Decisiones técnicas y de producto

Registro único de decisiones. Los demás documentos citan estos identificadores (`A-xx`, `P-xx`, `O-xx`).

- **A-xx — Aprobadas** por el propietario del producto. No se cambian sin justificación y nueva aprobación.
- **P-xx — Propuestas** en esta documentación (las marcadas *revisada* cambiaron en la auditoría técnica profunda; ver AUDITORIA_TECNICA_PROFUNDA). Se asumen en el diseño, pero **requieren aprobación explícita**.
- **O-xx — Abiertas**. Faltan datos o decisión; el diseño deja el punto parametrizado o como funcionalidad futura.

## 1. Decisiones aprobadas

| ID | Decisión | Consecuencia principal | Documentos |
|---|---|---|---|
| A-01 | PostgreSQL compartido con `tenant_id` y Row-Level Security (RLS). Aislamiento obligatorio en base de datos y en backend. Tablas separadas para plataforma y para restaurantes. | Toda tabla de negocio lleva `tenant_id`; no hay esquema ni base por tenant. | MODELO_MULTI_TENANT, MODELO_DATOS, SEGURIDAD |
| A-02 | Stack: React + Vite + TypeScript + Tailwind; Python + Django + DRF; PostgreSQL; Redis; Django Channels (WebSockets); Celery; PWA; API documentada. | Sin otros lenguajes ni microservicios en la primera versión. | ARQUITECTURA_TECNICA |
| A-03 | Monolito modular. | Un despliegue; límites entre módulos como apps Django. | ARQUITECTURA_TECNICA |
| A-04 | Moneda por defecto BOB; moneda y zona horaria configurables por restaurante; zona predeterminada `America/La_Paz`. La moneda de cobro de la suscripción SaaS es independiente. | `tenants.currency`, `subscriptions.billing_currency` separados. | MODELO_NEGOCIO, MODELO_DATOS |
| A-05 | Pagos de suscripción SaaS manuales, registrados por el superadmin. Sin pasarela (Stripe, PayPal u otras) hasta evaluar. | El portal del tenant "reporta" pagos; RestoOS los verifica. | MODELO_NEGOCIO, FLUJOS_OPERATIVOS |
| A-06 | MVP con **comprobantes internos** únicamente. Integración fiscal (SIAT u otra) es funcionalidad futura con arquitectura preparada. | Tabla de comprobantes internos; puerto `FiscalProvider` definido, sin implementación. | REGLAS_NEGOCIO, ARQUITECTURA_TECNICA |
| A-07 | Jerarquía Tenant → Sucursales. Usuario con acceso a una o varias sucursales. Marcas múltiples quedan para el futuro. | `branches.tenant_id`; la marca no es entidad en v1. | MODELO_MULTI_TENANT |
| A-08 | Vencimiento configurable: avisos previos, gracia por defecto de **7 días**, restricción o suspensión controlada, acceso para consultar y exportar, reactivación. Nunca se pierde información ni se interrumpe abruptamente una operación crítica (cierre de caja, órdenes abiertas). | Máquina de estados de suscripción; política en `billing_policies`. | REGLAS_NEGOCIO RN-SUB |
| A-09 | Sin proveedor de hosting definido. Evaluar regiones cercanas a Bolivia (p. ej. São Paulo). Virginia/US-East de los diseños no es una decisión. | Infraestructura descrita de forma neutra. | ARQUITECTURA_TECNICA §12 |
| A-10 | Web responsive + PWA (PC, tablet, móvil, pantallas de cocina). Español inicial con arquitectura i18n. | Sin app nativa en v1. | ARQUITECTURA_TECNICA §5 |
| A-11 | `DESIGN.md` es la referencia visual. Un único shell del restaurante con menú agrupado. Un shell de superadmin coherente. | Biblioteca de componentes derivada de los diseños. | INVENTARIO_PANTALLAS |
| A-12 | Planes iniciales: Básico, Profesional, Empresarial. Módulos, límites y precios configurables; ningún precio es definitivo. | Catálogo en base de datos. | MODELO_NEGOCIO |
| A-13 | Integraciones externas (pasarelas, bancos, delivery de terceros, WhatsApp, facturación electrónica) son **futuras**; no se muestran como activas. | Puertos y adaptadores, sin implementación. | ARQUITECTURA_TECNICA §10 |
| A-14 | Auditoría con trazabilidad de operaciones importantes. No se afirma almacenamiento criptográfico inmutable ni cadena de hashes hasta que se diseñe e implemente. | Bitácora append-only a nivel de aplicación y permisos de base de datos. | SEGURIDAD §8 |
| A-15 | El nombre RestoOS es provisional. | Nombre configurable en el frontend (`brand.ts`). | — |

## 1.1 Aprobaciones del propietario (2026-11-22)

El propietario aceptó **P-01 a P-31 como base arquitectónica**, con los ajustes A a F incorporados y con estas restricciones, que pasan a ser condiciones vinculantes:

1. Ningún rol de aplicación tendrá `BYPASSRLS`.
2. La plataforma no tendrá acceso directo a tablas de negocio.
3. El soporte permanece **desactivado** hasta aprobar O-11.
4. La autoaprobación del supervisor está **desactivada por defecto** (O-19 = 0).
5. Las operaciones de dinero usan idempotencia obligatoria.
6. La cola offline solo admite comandas y las acciones expresamente definidas (RN-OFF); los cobros nunca se encolan.
7. Las pruebas de aislamiento son obligatorias (ISO-01…ISO-29).
8. Se conserva el monolito modular.
9. **PgBouncer** se mantiene en la arquitectura, pero se valida primero Django + RLS sin pooler y después el pooling transaccional (ARQUITECTURA §12).
10. **M-8, M-9 y M-10 aprobadas** y aplicadas en MATRIZ_ROLES_PERMISOS (cobro de delivery solo en sus canales, exportación del auditor con datos sensibles enmascarados, separación de registro, aprobación y pago de gastos y proveedores: SoD-14).

Las decisiones abiertas O-xx que no bloquean la implementación se mantienen abiertas.

**Ajustes A–F solicitados e incorporados** (la redacción final queda pendiente de la revisión del propietario):

| Ajuste | Dónde | Resumen |
|---|---|---|
| A. Flujos por canal y cursores | TIEMPO_REAL §2.2–2.3; ARQUITECTURA §7.3; MODELO_DATOS `outbox_events` | La secuencia es por sucursal **y canal**; el hueco solo se mide dentro del flujo que el consumidor recibe; `stream_head`, orden binario de contadores, inicialización con `ON CONFLICT` |
| B. Inicio de sesión | MODELO_MULTI_TENANT §5.0; SEGURIDAD §2.5; MODELO_DATOS `identity_memberships` | Contexto de tenant desde la sesión y revalidación con RLS; funciones `auth.*` de `restoos_auth` que solo leen tablas de plataforma; sin enumeración |
| C. Producto → estación | MODELO_DATOS §4 | `station_code` en el producto, estaciones por sucursal con `code`, excepciones en `product_branch_stations` (P-32) |
| D. Idempotencia permanente | MODELO_DATOS (tabla de operaciones); `refunds`, `stock_adjustments`, `purchase_receipts` | Clave permanente `(tenant_id, idempotency_key)` en cada operación crítica y guarda natural para recepciones |
| E. Cola offline y precio | REGLAS RN-OFF-1…13; MODELO_DATOS `catalog_snapshots` | Arrendamiento de catálogo firmado por el servidor, precio verificable, revisión obligatoria si no se puede verificar, 12 h como propuesta |
| F. Aprovisionamiento | MODELO_MULTI_TENANT §4.3.1; ISO-23…26 | Lista permitida de grants de `seed_tenant`, protección y pruebas de recuperación |

## 2. Decisiones propuestas

> **Estado (2026-11-22):** P-01 a P-31 fueron **aprobadas** como base (ver §1.1). La tabla conserva su texto original y sus revisiones. P-32 sigue como propuesta.

| ID | Propuesta | Alternativa descartada y razón | Documentos |
|---|---|---|---|
| P-01 | **Autenticación con sesiones del servidor** (Redis) y cookie `HttpOnly`, `Secure`, `SameSite=Lax`, más CSRF. Terminales con PIN usan un dispositivo vinculado y emiten una sesión corta. | JWT en navegador: la revocación inmediata (requisito) y el uso con WebSocket resultan más complejos y el token es robable por XSS. | SEGURIDAD §2 |
| P-02 *(revisada)* | **Privilegios mínimos; ningún rol de aplicación tiene `BYPASSRLS`.** Roles: `restoos_owner` (DDL), `restoos_app` (RLS), `restoos_platform` (solo tablas de plataforma, **sin acceso a tablas de negocio**), `restoos_provisioner` (propietario sin inicio de sesión de funciones `SECURITY DEFINER` de alcance de un solo tenant) y `restoos_breakglass` (emergencia, fuera de la aplicación). Soporte y exportación se ejecutan con `restoos_app` bajo el contexto de un único tenant. | La versión anterior daba `BYPASSRLS` a `restoos_platform`: un fallo en la API de plataforma exponía todos los tenants a la vez. | MODELO_MULTI_TENANT §4 |
| P-03 | El tenant se fija en cada transacción con `set_config('app.tenant_id', ..., true)` (equivale a `SET LOCAL`), dentro de `ATOMIC_REQUESTS`. Compatible con PgBouncer en modo transacción. | `SET` de sesión: se filtraría entre peticiones al reutilizar conexiones. | MODELO_MULTI_TENANT §5 |
| P-04 *(revisada)* | **Outbox transaccional con secuencia por flujo, sin huecos y en orden de confirmación**: contador por `(tenant, flujo)` actualizado dentro de la transacción (flujo = sucursal o tenant). La reanudación **se sirve desde PostgreSQL**; Redis es solo difusión de baja latencia. Un hueco en `seq` delata un mensaje perdido. | `bigserial` asigna números al insertar, no al confirmar: una transacción lenta puede confirmar después de una posterior y un cursor `seq > N` la omitiría. | TIEMPO_REAL §2.1 |
| P-05 *(revisada)* | Cabecera `Idempotency-Key` obligatoria en operaciones críticas. **La clave se guarda además de forma permanente en la fila de negocio** (pagos, rondas, pedidos, aperturas y cierres de caja, ajustes) con `UNIQUE`; la tabla `idempotency_keys` (retención 72 h) solo guarda la respuesta repetible. Las operaciones encoladas caducan antes que la retención (P-27). | Con retención de 48 h y reintentos más largos, una clave purgada permitía duplicar un cobro. | ARQUITECTURA_TECNICA §7.1 |
| P-06 *(revisada)* | Concurrencia: `version` (bloqueo optimista) en pedidos, sesiones de mesa y de caja; `SELECT … FOR UPDATE` en pagos, cierre de caja y saldos de stock; unicidad parcial: **una mesa solo puede estar activa en una sesión** (`table_session_tables.is_active`), una sesión de caja abierta por caja. Orden de bloqueo fijo (ARQUITECTURA §7.3). | La unicidad por `table_sessions.table_id` no cubría mesas unidas. | REGLAS_NEGOCIO, MODELO_DATOS |
| P-07 | Inventario con **libro de movimientos** (`stock_movements`, solo se inserta) y saldo materializado por almacén e ingrediente. Stock negativo permitido con alerta por defecto (ver O-05). | Actualizar el saldo sin historial: no es auditable. | MODELO_DATOS §7 |
| P-08 | Claves primarias UUID (v7 donde se pueda, para orden temporal). El número visible de pedido es una secuencia por sucursal y día. | Enteros autoincrementales: facilitan enumerar registros. | MODELO_DATOS |
| P-09 | Dinero como `Decimal(14,2)`. Nunca `float`. Cantidades de stock `Decimal(14,4)`. | `float`: errores de redondeo. | MODELO_DATOS |
| P-10 *(revisada)* | Integridad por clases de tabla (append-only, transiciones controladas, editable hasta finalizar, corrección compensatoria) aplicada con **permisos de columna, triggers y políticas por comando**; nada se declara "inmutable" sin mecanismo. | La versión anterior solo revocaba `DELETE`. | MODELO_DATOS §16, SEGURIDAD §8 |
| P-11 | Frontend: React Router, TanStack Query, `vite-plugin-pwa` (Workbox), `react-i18next`, cliente tipado generado desde OpenAPI (`drf-spectacular`). | — | ARQUITECTURA_TECNICA §5 |
| P-12 | Celery con broker Redis; colas separadas (críticas, normales, lotes); cada tarea lleva `tenant_id` y fija el contexto RLS antes de ejecutar. | Tareas sin contexto: ejecutarían sin RLS. | ARQUITECTURA_TECNICA §9 |
| P-13 | Archivos en almacenamiento compatible con S3 detrás de una interfaz (`django-storages`); disco local en desarrollo. Proveedor pendiente (O-01). | — | ARQUITECTURA_TECNICA §12 |
| P-14 | Contenedores Docker; ASGI para HTTP y WebSocket; PgBouncer; separación de procesos web, ASGI, worker y beat. | — | ARQUITECTURA_TECNICA §12 |
| P-15 | Límites de módulos reforzados con `import-linter`: las apps solo dependen de la interfaz pública (`services.py`, `events.py`) de otras apps. | Convención sin control: el monolito se acopla. | ARQUITECTURA_TECNICA §3 |
| P-16 | Pruebas de aislamiento RLS obligatorias en la integración continua (suite `tests/isolation/`). Una falla bloquea el despliegue. | — | SEGURIDAD §11 |
| P-17 | 2FA obligatorio para superadmin, propietario y administrador; opcional para otros roles. | — | SEGURIDAD §2 |
| P-18 | 13 roles base (ver MATRIZ_ROLES_PERMISOS) más roles personalizados por tenant. | Los 5 roles de la pantalla de RBAC no cubren el documento maestro. | MATRIZ_ROLES_PERMISOS |
| P-19 | Numeración de comprobantes internos por sucursal y serie, correlativa sin saltos; las anulaciones generan un registro, no liberan el número. | — | REGLAS_NEGOCIO RN-PAG |
| P-20 | **Identidad global mínima**: `identities` guarda solo credenciales; los datos personales viven en `employee_profiles` del tenant; la relación es `memberships`. El rol de aplicación no puede leer `identities` (solo funciones de autenticación). Un administrador de tenant no puede cambiar la contraseña de una identidad compartida. | Una identidad única con datos personales expone empleados entre empresas. Alternativa descartada: una cuenta por tenant (duplica contraseñas y 2FA). | MODELO_DATOS §3, MODELO_MULTI_TENANT §9.1 |
| P-21 | **Aprovisionamiento** en una sola transacción sobre el alias `platform` (tablas de plataforma + función `provisioning.seed_tenant`), con `provisioning_jobs` idempotente y efectos externos (correo, archivos) por outbox. Ninguna operación abarca dos alias. | Dos conexiones no comparten transacción. | FLUJOS_OPERATIVOS F1 |
| P-22 | **Sesión de soporte** como sesión de tenant de solo lectura (rol `restoos_app`, un tenant, `READ ONLY`) autorizada por un `support_grant` con motivo, ticket y vencimiento. | Evita que la plataforma tenga acceso transversal. | SEGURIDAD §10 |
| P-23 | **Una sola fuente del estado de preparación**: `kitchen_ticket_items`. `order_items` guarda solo `service_status` (sin enviar, enviado, servido, anulado) y la preparación se lee por vista. | Dos estados para lo mismo se desincronizan. | MODELO_DATOS §5–6, REGLAS_NEGOCIO §5 |
| P-24 | **Caja**: conteo por denominación (`cash_counts`), fórmula de efectivo esperado única, reembolsos por método (solo el efectivo mueve el cajón), reportes X/Z ligados a la sesión de caja. | Importes totales no soportan el diseño ni la conciliación. | REGLAS_NEGOCIO §7–8 |
| P-25 | **Autorización con un solo supervisor**: no hay autoaprobación por defecto; opción configurable de autoaprobación con límite bajo y aviso al propietario (O-19), y **aprobación remota** desde otra sesión con permiso. | Sin esto, el supervisor único queda bloqueado o se comparten PIN. | MATRIZ §6 |
| P-26 | **Política de PIN única**: 3 fallos consecutivos bloquean al **usuario en esa terminal** 5 minutos; 10 fallos por hora bloquean al usuario hasta desbloqueo de un administrador; 20 fallos en 10 minutos bloquean la terminal 5 minutos. | SEGURIDAD y FLUJOS decían cosas distintas. | SEGURIDAD §2.3 |
| P-27 | **Cola offline**: caducidad de 12 h (configurable, O-21); retención de idempotencia 72 h; precio de la comanda = precio vigente al momento de captura estimado sin depender del reloj del dispositivo; resultado **por línea**; nada se muestra como confirmado hasta la respuesta del servidor. | Evita duplicados y estados engañosos. | REGLAS_NEGOCIO §5.3, FLUJOS F13 |
| P-28 | **Hitos separados**: MVP funcional (fin de fase 4), prueba interna, piloto controlado y lanzamiento comercial; fase 8 dividida en 8A (antes del piloto) y 8B (antes del lanzamiento). | Los hitos estaban mezclados. | ROADMAP §1, §10, §14 |
| P-29 | **Clasificación de operaciones** (`read`, `export`, `settle`, `create`) para `restricted` y `suspended`; la restricción se hace efectiva en un corte controlado (O-19b). | Garantiza cerrar lo pendiente sin abrir operaciones nuevas. | REGLAS_NEGOCIO RN-SUB-6 |
| P-30 | **Catálogo de permisos como fuente única** (archivo versionado) del que se generan roles base, pruebas rol × endpoint y visibilidad del menú. | Matriz, backend y menú podían divergir. | MATRIZ §7 |
| P-31 | **Eventos de dominio con dos vías**: manejadores **síncronos dentro de la transacción** para efectos críticos (stock, tickets) y **outbox** para la difusión a clientes. | Se mezclaban en ARQUITECTURA §3 y FLUJOS F4. | ARQUITECTURA §3, §7.4 |
| P-32 | **Producto → estación por sucursal**: el producto lleva `station_code` del tenant; cada sucursal define sus estaciones con ese `code`; `product_branch_stations` permite excepciones; la estación se resuelve al enviar y se guarda como instantánea | Una estación por producto a nivel tenant no sirve cuando las sucursales tienen cocinas distintas | MODELO_DATOS §4 |

## 3. Decisiones abiertas

| ID | Tema | Impacto si no se decide | Propuesta por defecto | Bloquea |
|---|---|---|---|---|
| O-01 | Proveedor y región de hosting; almacenamiento de archivos; correo transaccional | No se puede desplegar un entorno de pruebas real | Evaluar São Paulo; diseño agnóstico | Fase 0 |
| O-02 | Proveedor de pagos SaaS | Ninguno (los pagos son manuales) | Mantener manual | Nada |
| O-03 | Integración fiscal de Bolivia: alcance, proveedor, momento | Los restaurantes siguen facturando por su cuenta | Puerto `FiscalProvider` sin implementación | Fase posterior a 8 |
| O-04 | Retención de datos operativos y de auditoría (años) y política de borrado al cancelar contrato | No se puede cerrar la política legal | Conservar indefinidamente hasta decidir | Fase 8 |
| O-05 | Política por defecto de stock negativo | Afecta la venta de productos agotados | Permitir con alerta; configurable por almacén | Fase 5 |
| O-06 | Precios, add-ons y descuentos comerciales | La pantalla de planes queda sin cifras | "A definir" | Lanzamiento comercial |
| O-07 | Marca definitiva | Cambio de textos y dominios | Nombre provisional RestoOS | Lanzamiento |
| O-08 | Canales de notificación externos (correo, push, SMS, WhatsApp oficial) y sus proveedores | Solo notificación interna y sonora | Interna + sonora + push web (PWA) | Fase 3 (push) |
| O-09 | Hardware de impresión soportado y agente local | Impresión por diálogo del navegador | Navegador + ESC/POS por agente local opcional | Fase 4 |
| O-10 | Redondeo, propina y topes de descuento por defecto | Reglas de caja sin valores iniciales | Redondeo a 0,01; propina 10 % sugerida; descuento sin PIN hasta 5 % (todos configurables) | Fase 4 |
| O-11 | Sesión de soporte (suplantación) | La pantalla de clientes muestra el botón | Sesión de solo lectura, con motivo, 1 hora, auditada (ver SEGURIDAD §10) | Fase 1 |
| O-12 | Modo offline: alcance real | Expectativas del cliente | Cola de comandas con reintento idempotente; cobros siempre con servidor | Fase 3 |
| O-13 | Prueba gratuita: ¿existe? ¿cuántos días? | Plantilla de plan | Configurable por plan; sin valor fijo | Fase 1 |
| O-14 | Extensión de gracia: límite por periodo | Abuso del recurso | Solicitud con aprobación del superadmin; sin límite fijo | Fase 1 |
| O-15 | Objetivos de disponibilidad comprometidos (SLA) | No se pueden prometer 99,9 % o más | Objetivo interno de 99,5 % en v1; sin compromiso contractual | Lanzamiento |
| O-16 | Funciones de IA, OCR y bots de WhatsApp vistos en diseños | Alcance | Fuera de alcance; las pantallas se ajustan | Fase 5–6 |
| O-17 | Idiomas adicionales | Solo es una arquitectura preparada | Español; inglés como primer candidato | Posterior |
| O-18 | Facturación electrónica por país distinto de Bolivia | Ninguno ahora | Futuro | — |
| O-19 | Límite de autoaprobación del supervisor (P-25) y de escalamiento | Un supervisor único queda sin salida | 0 (desactivada) | Fase 3 |
| O-20 | ¿La plataforma ve importes de venta agregados por tenant? | Alcance de métricas | Solo conteos (pedidos, usuarios, sucursales, almacenamiento) | Fase 7 |
| O-21 | Caducidad de la cola offline | Duplicados y retención | 12 h | Fase 3 |
| O-22 | RLS adicional por sucursal (`app.branch_ids`) | Defensa extra para usuarios de una sola sucursal | No en v1: complica reportes consolidados y transferencias; revisar tras el piloto | Fase 8 |
| O-23 | Procedimiento de `restoos_breakglass` (quién, doble control, registro) | Operación de emergencia | Doble control y registro de servidor | Fase 8A |

## 4. Contradicciones detectadas y resolución

| # | Contradicción | Origen | Resolución |
|---|---|---|---|
| C-1 | Diseños mostraban SIAT, certificados y transmisión | Pantallas originales | Eliminado (A-06). Ver NORMALIZACION_INTERFACES |
| C-2 | Diseños mostraban Stripe, PayPal y tarjeta | Pantallas originales | Eliminado (A-05) |
| C-3 | Región Virginia y esquemas por tenant en pantallas | Pantallas originales | Eliminado (A-01, A-09) |
| C-4 | Nombres y precios de plan distintos | Pantallas originales | Unificado (A-12) |
| C-5 | Terminales desconectados al suspender | Pantallas originales | Contradice A-08; reemplazado por modo restringido |
| C-6 | "Registro criptográfico inmutable" en auditoría | Pantallas originales | Eliminado (A-14) |
| C-7 | Documento maestro §21 pide idempotencia y el diseño PWA muestra cola local | Documento maestro | Resuelto con P-05 y O-12 |
| C-8 | El diseño de RBAC muestra 5 roles; el documento maestro pide al menos 13 | Pantalla vs. documento | P-18 |
| C-9 | Moneda de cobro SaaS en USD en diseños; moneda del restaurante BOB | Pantallas | A-04: independientes; mostrar ambas |
| C-10 | Hosting "Virginia" y SLA 99,99 % | Pantallas | O-01, O-15 |
| C-11 | F1 describía una transacción única entre los alias `default` y `platform` | Auditoría técnica | P-21 |
| C-12 | `outbox_events.seq` como `bigserial` descrito como secuencia por tenant | Auditoría técnica | P-04 |
| C-13 | Bloqueo de PIN: terminal (SEGURIDAD) o usuario (FLUJOS) | Auditoría técnica | P-26 |
| C-14 | Estado de preparación en `order_items` y en `kitchen_ticket_items` | Auditoría técnica | P-23 |
| C-15 | RN-ORD-13 (cierre con pago y entrega) frente a F6 (cierre al saldo cero) | Auditoría técnica | REGLAS_NEGOCIO RN-ORD-16 |
| C-16 | Todos los reembolsos afectaban el efectivo de la caja | Auditoría técnica | P-24 |
| C-17 | Piloto citado al final de la fase 4 y de la fase 8 | Auditoría técnica | P-28 |
| C-18 | `restoos_platform` con `BYPASSRLS` y acceso a todos los tenants | Auditoría técnica | P-02 |
