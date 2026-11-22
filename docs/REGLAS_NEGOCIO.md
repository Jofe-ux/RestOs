# Reglas de negocio

Cada regla tiene un identificador `RN-<área>-<n>`. Las reglas con valores configurables indican el parámetro; los valores por defecto son **propuestas** salvo los marcados como aprobados (A-xx). Los estados citados están definidos en MODELO_DATOS §11.

## 0. Principios transversales (RN-GEN)

| ID | Regla |
|---|---|
| RN-GEN-1 | El servidor calcula todos los importes (subtotal, impuestos, descuentos, total, saldo, cambio). Ningún importe enviado por el cliente se acepta como verdad |
| RN-GEN-2 | Toda entidad de negocio pertenece a un tenant; las operativas, además, a una sucursal |
| RN-GEN-3 | Los datos financieros, de inventario y de auditoría **no se editan ni se borran**. Una corrección es un registro nuevo que referencia al anterior (reverso o ajuste) |
| RN-GEN-4 | La hora oficial es la del servidor. El `business_date` se calcula con la zona horaria del tenant (por defecto `America/La_Paz`) |
| RN-GEN-5 | Las operaciones críticas exigen motivo (catálogo + texto) y quedan en `audit_log` con el usuario que solicita y, si aplica, el que autoriza |
| RN-GEN-6 | Los documentos guardan una instantánea de nombre, precio y responsable; cambios posteriores no alteran el histórico |
| RN-GEN-7 | Las operaciones críticas son idempotentes (`Idempotency-Key`) y usan control de concurrencia (ARQUITECTURA §7) |
| RN-GEN-8 | Un conflicto responde `409` con el estado actual del recurso y el responsable, para que la interfaz pueda mostrarlo |
| RN-GEN-9 | Nada se elimina en silencio: lo "eliminado" por el usuario es desactivado o anulado y sigue en el historial |
| RN-GEN-10 | El **comprobante interno** no es documento fiscal. Toda pantalla y documento impreso lo indica; el documento fiscal oficial es una funcionalidad futura (A-06) |
| RN-GEN-11 | Las personas dentro de un tenant se identifican por `memberships.id`. Ninguna regla ni consulta de negocio usa la identidad global (MODELO_MULTI_TENANT §9.1) |
| RN-GEN-12 | Cada tabla pertenece a una clase de integridad (MODELO_DATOS §16). Ninguna operación de la aplicación edita o elimina un registro de clase A, ni cambia columnas fuera de las permitidas en clase B |

## 1. Módulos y planes (RN-MOD)

| ID | Regla |
|---|---|
| RN-MOD-1 | Un módulo solo puede activarse si sus dependencias están activas (MODELO_NEGOCIO §4) y si el plan o un add-on lo incluye |
| RN-MOD-2 | Desactivar un módulo oculta sus pantallas y rechaza sus endpoints (`403 module_not_enabled`); **conserva todos sus datos** |
| RN-MOD-3 | Reactivar restaura el acceso a los datos históricos sin migración |
| RN-MOD-4 | Si un módulo se desactiva, los eventos que le conciernen se ignoran sin error (p. ej. `inventory` sin activar no consume stock) |
| RN-MOD-5 | Los límites del plan (`plan_limits`) se validan al crear: sucursal, usuario activo, terminal, pantalla KDS; superar el límite devuelve `409 limit_reached` con enlace a "Mi suscripción" |

## 2. Suscripciones y vencimientos (RN-SUB)

Estados: `trialing`, `active`, `grace`, `restricted`, `suspended`, `cancelled`, `expired_trial` (diagrama en MODELO_NEGOCIO §5).

| ID | Regla |
|---|---|
| RN-SUB-1 | Una tarea programada (cada hora, convergente) evalúa cada suscripción y fija el estado según fechas y política. Ejecutarla varias veces da el mismo resultado |
| RN-SUB-2 | Se envían avisos en `billing_policies.notice_days` (por defecto 15, 7, 3 y 1 días antes) por notificación interna y, cuando exista el canal, por correo (O-08) |
| RN-SUB-3 | Al llegar `current_period_end` sin pago verificado → `grace`. El periodo de gracia es `grace_days` (**por defecto 7**, A-08), configurable por política y por suscripción; no se fija ningún otro valor como definitivo |
| RN-SUB-4 | En `grace` la operación es completa. Se muestra un aviso visible a administradores y gerentes |
| RN-SUB-5 | Al terminar la gracia → `restricted` (o `suspended` si la política así lo indica). La transición se hace efectiva en un **corte controlado**: lo primero que ocurra entre (a) que el tenant no tenga cajas ni sesiones de mesa abiertas y (b) la hora local de corte `restriction_cutoff_local` (propuesta 04:00) posterior al fin de gracia. Hasta entonces rige `grace` |
| RN-SUB-6 | **Modo `restricted` y `suspended`**. Cada operación de la API pertenece a una clase (`read`, `export`, `settle`, `admin`, `create`; ARQUITECTURA §4, P-29). Se **permiten** `read`, `export` y `settle`; se **rechazan** las `create` con `402 subscription_restricted`. `admin` se permite en `restricted` y, en `suspended`, solo a propietario y administrador. Tabla de clasificación abajo. Los parámetros `allow_close_cash`, `allow_resolve_orders` y `allow_export` de la política pueden restringir aún más `settle` y `export` |
| RN-SUB-7 | Una orden o caja abierta antes del bloqueo **no se interrumpe**: sigue operable solo para su cierre. Un cobro iniciado antes del bloqueo se completa |
| RN-SUB-8 | **El vencimiento nunca elimina información.** Ningún proceso automático borra datos por motivos de suscripción (A-08) |
| RN-SUB-9 | El tenant **reporta** un pago (`payment_reports`). Solo el superadmin lo **verifica** y lo convierte en `subscription_payments`. Verificar extiende `current_period_end`, reactiva (`active`) y registra auditoría. El periodo cubierto lo define quien verifica; por defecto continúa desde el vencimiento anterior |
| RN-SUB-10 | Un pago verificado puede **anularse** con motivo (nunca borrarse); la suscripción se recalcula |
| RN-SUB-11 | `suspended` solo lo aplica el superadmin, con motivo. En `suspended` pueden iniciar sesión el propietario y el administrador (exportar, reportar pagos) y los usuarios que **tengan pendientes propios** (caja abierta a su nombre u órdenes abiertas asignadas) solo para cerrarlos. El resto recibe `403 account_suspended` |
| RN-SUB-12 | Extensión de gracia: el tenant la solicita (`grace_extensions`); el superadmin aprueba con `extra_days`. Cada decisión se audita. No existe extensión automática (O-14) |
| RN-SUB-13 | Cambio de plan: se valida el uso actual contra los límites del nuevo plan; si lo excede, se rechaza con la lista de excesos. Si es posible, aplica desde la fecha indicada; el superadmin ajusta importes manualmente |
| RN-SUB-14 | Agregar una sucursal: permitido si no excede `max_branches`; si lo excede, se pide add-on o cambio de plan |
| RN-SUB-15 | Prueba gratuita: `trial_days` del plan (0 = sin prueba). Al terminar sin pago → `expired_trial` con las mismas restricciones de `restricted` (O-13) |
| RN-SUB-16 | La moneda de cobro (`billing_currency`) es independiente de la moneda del restaurante (A-04). Cuando difieren se muestra equivalencia referencial con el tipo de cambio configurado |
| RN-SUB-17 | Cancelación: `cancelled` conserva los datos durante la política de retención (O-04) y mantiene la exportación del propietario |

### Clasificación de operaciones en `restricted` y `suspended`

| Clase | Operaciones | `restricted` | `suspended` |
|---|---|---|---|
| `read` | Consultar pedidos, mesas, caja, inventario, reportes, auditoría | Sí | Propietario y administrador |
| `export` | Exportar datos | Sí | Propietario y administrador |
| `settle` (liquidar lo pendiente) | Cobrar y dividir cuentas **ya abiertas**, propinas, descuentos autorizados sobre cuentas abiertas, anular o cancelar ítems o pedidos abiertos con autorización, reembolsos de pagos de la sesión abierta, marcar ítems como servidos, **cocina: recibir, preparar y marcar listo tickets existentes**, confirmar cambios de cocina, pedir la cuenta, cerrar la sesión de mesa y confirmar limpieza, iniciar y confirmar el cierre de caja, retiros de cierre, aprobar o rechazar autorizaciones pendientes, recibir mercadería de órdenes de compra ya enviadas, entregar y cobrar pedidos de delivery ya recibidos, reportar pagos de suscripción | Sí | Solo quien tiene pendientes propios, más propietario y administrador |
| `admin` | Configuración, menú, usuarios y roles (desactivar), ajustes | Sí | Propietario y administrador |
| `create` (abrir operaciones nuevas) | Abrir mesa, crear pedido, **agregar ítems o una nueva ronda a un pedido abierto**, pedidos QR/delivery/para llevar nuevos, abrir caja, reservas nuevas, órdenes de compra nuevas, ajustes y transferencias de stock, gastos nuevos, reabrir cuentas cerradas | **No** (`402`) | **No** |

Consecuencia operativa: un cliente que pida una segunda ronda después del corte no puede hacerlo; el mesero ve un aviso claro. Por eso el corte es controlado (RN-SUB-5) y la gracia da aviso previo. Cada endpoint declara su clase y una prueba falla si falta (SEG-16).

### Criterios de aceptación (suscripción)

| ID | Criterio |
|---|---|
| AC-SUB-01 | **Dado** una suscripción que vence hoy sin pago, **cuando** corre la evaluación, **entonces** pasa a `grace`, la operación continúa y el administrador ve el aviso. |
| AC-SUB-02 | **Dado** `grace_days = 7`, **cuando** pasan 7 días sin pago, **entonces** pasa a `restricted`; crear un pedido devuelve `402` y cobrar una orden ya abierta funciona. |
| AC-SUB-03 | **Dado** una suscripción `restricted` con caja abierta, **cuando** el cajero cierra la caja, **entonces** el cierre se completa. |
| AC-SUB-04 | **Dado** un tenant `restricted`, **cuando** el propietario exporta ventas del último año, **entonces** recibe el archivo con todos los datos. |
| AC-SUB-05 | **Dado** un pago reportado, **cuando** el superadmin lo verifica, **entonces** la suscripción pasa a `active`, se extiende el periodo y las terminales operan sin reiniciar. |
| AC-SUB-06 | **Dado** cualquier estado, **cuando** se revisa la base de datos tras 12 meses de mora, **entonces** no se eliminó ningún registro. |
| AC-SUB-07 | **Dado** un cambio de plan cuyo límite de sucursales es menor al uso actual, **cuando** el superadmin lo intenta, **entonces** el sistema lo rechaza e indica el exceso. |
| AC-SUB-08 | **Dado** que la tarea de evaluación se ejecuta dos veces seguidas, **cuando** no cambió ninguna fecha, **entonces** no hay efectos adicionales ni avisos duplicados. |
| AC-SUB-09 | **Dado** un tenant `restricted` con una mesa abierta y un ticket en cocina, **cuando** el mesero intenta agregar una ronda, **entonces** recibe `402`; **y cuando** cocina marca el ticket listo, el mesero lo sirve y el cajero cobra y cierra la caja, **entonces** todo se completa. |
| AC-SUB-10 | **Dado** un tenant `suspended`, **cuando** un cajero sin pendientes intenta iniciar sesión, **entonces** recibe `403`; **y cuando** un cajero con su caja abierta inicia sesión, **entonces** solo puede cerrarla y liquidar sus órdenes. |
| AC-SUB-11 | **Dado** el fin de gracia con una mesa abierta, **cuando** llega la evaluación, **entonces** el estado sigue en `grace` hasta el corte controlado (RN-SUB-5). |

## 3. Mesas y salón (RN-MES)

Estado visible de mesa: `available`, `occupied`, `reserved`, `bill_requested`, `needs_cleaning`, `out_of_service`. Se **deriva** de `table_sessions`, `reservations` y `tables.status_override` (MODELO_DATOS §11).

```mermaid
stateDiagram-v2
  [*] --> available
  available --> reserved: llega la ventana de una reserva
  reserved --> available: reserva cancelada o vencida
  reserved --> occupied: reserva sentada
  available --> occupied: abrir mesa
  occupied --> bill_requested: pedir cuenta
  bill_requested --> occupied: agregar productos
  bill_requested --> needs_cleaning: pedidos cerrados (pagados y entregados)
  occupied --> needs_cleaning: pedidos cerrados, o sesión cancelada sin consumo
  needs_cleaning --> available: limpieza confirmada
  available --> out_of_service: fuera de servicio con motivo
  out_of_service --> available: reactivar
```

| ID | Regla |
|---|---|
| RN-MES-1 | Una mesa tiene a lo sumo una sesión activa: `UNIQUE (table_id) WHERE is_active` en `table_session_tables` (cubre mesas unidas). Abrir una mesa ocupada devuelve `409 table_already_open` con el mesero responsable |
| RN-MES-2 | Al abrir se registra comensales, mesero responsable y hora. La mesa pasa a `occupied` y el cambio se difunde en tiempo real |
| RN-MES-3 | Modalidades de atención (configurable por sucursal): **asignada** (solo el responsable o un gerente agrega productos) o **compartida** (cualquier mesero con permiso agrega y queda su nombre en cada ítem) |
| RN-MES-4 | Unir mesas crea una sola sesión que cubre varias mesas; la capacidad es la suma. Separar solo es posible si cada pedido y pago puede asignarse sin ambigüedad o si no hay consumo |
| RN-MES-5 | Transferir una mesa cambia el responsable; exige el permiso `floor.session.transfer` o la autorización de un gerente; se notifica a ambos meseros y se audita |
| RN-MES-6 | Pedir la cuenta registra `bill_requested_at` en la sesión (estado visible `bill_requested`) y notifica a caja. Agregar un producto devuelve la sesión a `occupied` |
| RN-MES-7 | La mesa pasa a `needs_cleaning` cuando **todos los pedidos de la sesión están cerrados** (cuenta pagada **y** entrega completada, RN-ORD-16), no cuando el saldo llega a cero. Si la cuenta está pagada pero queda entrega pendiente, la mesa sigue `occupied` con la marca "cobrada · entrega pendiente". Solo la confirmación de limpieza la libera a `available` |
| RN-MES-8 | Una mesa `reserved` no se abre sin autorización durante la ventana previa a la reserva (`reservation_hold_minutes`, sugerido 30, configurable). Si se abre, la reserva debe reasignarse o avisarse |
| RN-MES-9 | `out_of_service` exige motivo y no puede tener sesión abierta |
| RN-MES-10 | Ocupar una mesa que esté en `needs_cleaning` requiere confirmar la limpieza o permiso de gerente |

## 4. Menú, precios y disponibilidad (RN-CAT)

| ID | Regla |
|---|---|
| RN-CAT-1 | El precio efectivo se resuelve por la regla más específica vigente (sucursal, canal, horario); si no hay, el `base_price` |
| RN-CAT-2 | Un producto inactivo o no disponible no puede agregarse a pedidos nuevos |
| RN-CAT-3 | "Agotado" lo marcan cocina, gerente, encargado o inventario, con motivo opcional. Se difunde a meseros, QR y POS en tiempo real |
| RN-CAT-4 | Un producto agotado **después** de agregarse a una orden no enviada impide enviarlo (`409 product_sold_out`) y señala la línea; si ya se envió, el ítem sigue vigente y se notifica al mesero para decidir (cambiar o cancelar con autorización) |
| RN-CAT-5 | Los modificadores obligatorios deben cumplir `min_select` y `max_select`; el servidor lo valida |
| RN-CAT-6 | Cambiar el precio no afecta ítems ya agregados (precio instantáneo); afecta pedidos nuevos |
| RN-CAT-7 | Modificar precios requiere `menu.price.modify` y genera auditoría con valor anterior y nuevo |
| RN-CAT-8 | Un combo descuenta los componentes; el precio del combo es independiente de la suma de partes |

## 5. Pedidos (RN-ORD)

### 5.1 Máquinas de estado separadas

El pedido **no** tiene un único estado. Cuatro estados independientes evitan inconsistencias:

```mermaid
stateDiagram-v2
  direction LR
  state "Ciclo de vida del pedido (orders.lifecycle_status)" as L {
    [*] --> draft
    draft --> open: confirmar o enviar primera ronda
    open --> closed: pagado por completo y todo servido
    draft --> cancelled
    open --> cancelled: con autorización si hubo envío
  }
```

```mermaid
stateDiagram-v2
  direction LR
  state "Estado de pago (orders.payment_status)" as P {
    [*] --> unpaid
    unpaid --> partially_paid: pago parcial
    partially_paid --> paid: saldo = 0
    unpaid --> paid: pago total
    paid --> partially_refunded: reembolso parcial
    paid --> refunded: reembolso total
    partially_refunded --> refunded
  }
```

```mermaid
stateDiagram-v2
  direction LR
  state "Preparación por ítem (kitchen_ticket_items.status)" as I {
    [*] --> pending: ronda enviada
    pending --> received: la estación recibe el ticket
    received --> preparing: inicia preparación
    preparing --> ready: listo
  }
```

| Concepto | Dónde vive | No se mezcla con |
|---|---|---|
| Estado del pedido | `orders.lifecycle_status` | Pago, preparación, mesa, caja |
| Estado de pago | `orders.payment_status` | Preparación |
| Preparación | **`kitchen_ticket_items.status`** (única fuente; el ticket se deriva de sus ítems) | Pago |
| Servicio del ítem (sin enviar, enviado, servido, anulado) | `order_items.service_status` | Preparación |
| Estado de la mesa | `table_sessions.status` | Pedido |
| Estado de la caja | `cash_sessions.status` | Pedido |

Ejemplo válido: pedido `open`, `payment_status = unpaid`, ítems con preparación `ready` y `preparing` mezclados. Los ítems no guardan un segundo estado de preparación: `order_items.service_status` solo dice si fue enviado, servido o anulado (P-23).

### 5.2 Reglas

| ID | Regla |
|---|---|
| RN-ORD-1 | Un pedido pertenece a una sucursal y, en salón, a una sesión de mesa. Servicios: `dine_in`, `takeaway`, `delivery`, `qr` |
| RN-ORD-2 | Cada envío a cocina crea una **ronda** (`order_rounds`) con número consecutivo; agregar productos tras enviar crea una ronda nueva |
| RN-ORD-3 | Antes de enviar, el mesero puede agregar, quitar y cambiar libremente (queda en `order_events`) |
| RN-ORD-4 | Enviar a cocina divide los ítems por estación y crea un `kitchen_ticket` por estación y ronda. Enviar la misma ronda dos veces no duplica (idempotencia + `UNIQUE(order_id, round_no)`) |
| RN-ORD-5 | Después de enviar, los cambios **no son silenciosos**: agregar = ronda nueva; cambiar cantidad o modificadores = cancelar el ítem (con las reglas de RN-ORD-7) y agregar uno nuevo; la cocina recibe `ticket.item_changed` con marca "MODIFICADO" y debe confirmar |
| RN-ORD-6 | Las observaciones y alergias de un ítem ya enviado pueden ampliarse; se notifican como cambio crítico a cocina |
| RN-ORD-7 | **Anulación de ítems** según etapa (`item_voids.stage`): |

| Etapa del ítem | Quién puede | Autorización | Efecto en cocina | Efecto en inventario |
|---|---|---|---|---|
| `before_send` (`service_status = unsent`) | Mesero, cajero | No | Ninguno | Ninguno |
| `not_started` — cocina `pending` (el ticket aún no fue recibido) | Mesero y cajero solicitan | **Sí** (`order.cancel.authorize`) | El ticket se marca "CANCELADO" | Se **revierte de inmediato** (`return_in`): cocina nunca recibió el ítem |
| `not_started` — cocina `received` | Ídem | **Sí** | Alerta destacada; la estación confirma la cancelación y declara si **ya había empezado** (`already_started`) | Se decide con la confirmación de cocina: `false` → `return_in`; `true` → merma. Sin confirmación en `void_ack_timeout` → se trata como iniciado (merma) y se avisa al gerente |
| `started` — cocina `preparing` o `ready`, aún no servido | Solicitan; autoriza gerente | **Sí** | El ticket muestra la cancelación; lo preparado no se detiene | **No se revierte**: `waste_record` (`void_after_prep`) |
| `served` | — | — | — | No es una anulación: se trata como devolución (RN-PAG-9) |

| ID | Regla |
|---|---|
| RN-ORD-8 | Toda anulación guarda usuario solicitante, autorizador, fecha, motivo, ítem y etapa. No se elimina la fila |
| RN-ORD-9 | Cancelar un pedido completo: sin ítems enviados → libre; con ítems enviados → autorización; con pagos → primero se reembolsan |
| RN-ORD-10 | El número visible del pedido es consecutivo por sucursal y día; no se reutiliza |
| RN-ORD-11 | Segunda ronda: se conserva el mismo pedido y la misma cuenta; el total acumulado se actualiza |
| RN-ORD-12 | Un ítem pasa a `service_status = served` solo si su estado de cocina es `ready` (o es un producto sin preparación). Cocina no puede marcar `served`; lo hace el mesero |
| RN-ORD-13 | El pedido pasa a `closed` solo cuando se cumple RN-ORD-16 (cuenta pagada **y** entrega completada). **Pagar no cierra el pedido por sí solo** |
| RN-ORD-14 | Pedido QR: se crea en estado `draft`/pendiente de confirmación según la configuración; el restaurante lo confirma o se confirma automáticamente. El cliente no puede cancelar un ítem enviado |
| RN-ORD-15 | Cada mutación de pedido exige `If-Match: <version>`; si no coincide, `409` con el estado vigente |
| RN-ORD-16 | Seis conceptos distintos, cada uno con su dato (tabla en §5.4) |
| RN-ORD-17 | **Etapa de anulación**: se calcula en el servidor **al autorizar**, bloqueando el ítem de cocina (`FOR UPDATE`), no cuando se solicita. Si la cocina cambió de estado entre la solicitud y la autorización, manda el estado vigente |
| RN-ORD-18 | Un ítem solo se anula una vez: `UNIQUE` sobre `item_voids(order_item_id)` por cantidad pendiente; reintentos con la misma `Idempotency-Key` devuelven el mismo resultado |

### 5.3 Comandas encoladas sin conexión (RN-OFF)

La PWA puede guardar una **comanda** (nueva ronda de un pedido en una mesa ya abierta) y marcar un ítem como servido sin conexión (P-27, O-12, O-21). Todo lo demás exige servidor.

| ID | Regla |
|---|---|
| RN-OFF-1 | **No se confía en fechas ni precios del dispositivo.** Una comanda encolada lleva el **token de arrendamiento del catálogo** que el servidor entregó al descargarlo (`snapshot_version`, `content_hash`, `issued_at`, `expires_at`, firmados) y, por línea, el `shown_price` que vio el empleado. Los instantes de captura que declare el dispositivo (`queued_at`) son **solo informativos**: no se usan para decidir precio ni vigencia |
| RN-OFF-2 | Una acción cuya operación el servidor no pueda situar dentro de su arrendamiento se trata según RN-OFF-4. Además, una acción con más de `offline_queue_ttl` (propuesta 12 h) desde que se encoló según los **tiempos del servidor** (primer intento recibido − `issued_at` del arrendamiento) se rechaza con `410 expired_operation` y el empleado la rehace |
| RN-OFF-3 | **Resultado por línea.** El servidor responde aceptada, rechazada o a revisar para **cada ítem**. Solo los ítems aceptados crean ronda y ticket; los demás vuelven al mesero como borrador con el motivo |
| RN-OFF-4 | **Verificación de precio.** El servidor acepta una línea al precio mostrado solo si: (a) la firma del arrendamiento es válida; (b) el servidor **recibe** la comanda antes de `expires_at` (como la captura ocurrió antes del envío, el arrendamiento estaba vigente); (c) `snapshot_version` existe y `content_hash` coincide; y (d) `shown_price` pertenece a los precios admisibles del producto, variante y modificadores en esa versión. Si se cumple, se cobra **el menor** entre el precio mostrado y el vigente al procesar, y se guarda la diferencia. **Nunca se cobra un precio superior al mostrado** |
| RN-OFF-5 | **Producto agotado** entre la captura y el procesamiento: la línea se rechaza (`product_sold_out`); el resto se acepta; el mesero decide reemplazar o quitar |
| RN-OFF-6 | **Mesa modificada por otro empleado**: sesión cerrada o cancelada → toda la comanda se rechaza (`session_closed`) y vuelve como borrador; sesión transferida o asignada a otro mesero → si la sucursal opera en modalidad compartida se acepta con el nombre de quien la capturó, si es asignada queda **a revisar** sin aplicarse hasta que el mesero la reenvíe o un supervisor la autorice; mesas unidas o cambio de comensales no afectan. Agregar una ronda no requiere `If-Match` del pedido porque es una operación aditiva |
| RN-OFF-7 | **Estados visibles**: `En cola` (no enviada), `Enviando`, `Aceptada por el servidor` (solo tras una respuesta 2xx con resultado por línea), `A revisar`, `Rechazada`, `Caducada`. **Nunca** se muestra "enviada a cocina" ni "confirmada" antes de la aceptación del servidor |
| RN-OFF-8 | La cocina solo ve lo aceptado. El tiempo objetivo del ticket cuenta desde la recepción del servidor y muestra además `captured_at` para que se vea la demora previa |
| RN-OFF-9 | Las acciones en cola se envían en orden por dispositivo; cada una es independiente. El fallo de una no bloquea las siguientes, salvo que dependan de ella (p. ej. servir un ítem de una comanda rechazada) |
| RN-OFF-10 | Cobros, anulaciones, descuentos, reembolsos, caja, stock y apertura de mesa **no** se encolan |
| RN-OFF-11 | **Revisión de precio.** Si el arrendamiento venció antes de recibirse la comanda, no se puede verificar, la firma o el *hash* no coinciden, la versión fue purgada, o el precio mostrado no es admisible, las líneas afectadas quedan `price_status = pending_review`. El pedido **no puede cobrarse** mientras haya líneas en revisión |
| RN-OFF-12 | El mesero puede liberar a cocina las líneas en revisión (el cliente está esperando; el precio no afecta la preparación). El precio se resuelve después: si el vigente es **menor o igual** al mostrado se cobra el vigente; si es **mayor**, solo un supervisor puede autorizar cobrar el mostrado (cortesía) o el cliente debe aceptar el nuevo precio. Todo queda en `audit_log` |
| RN-OFF-13 | **Arrendamiento**: el dispositivo descarga el catálogo (por sucursal y canal) al conectarse y al recibir `catalog.version_changed`; cada descarga correcta renueva `expires_at` a `issued_at + offline_snapshot_ttl` (propuesta 12 h, igual que la cola, O-21). Sin descarga nueva el dispositivo se queda con el arrendamiento anterior. El dispositivo no calcula la vigencia con su reloj: muestra el aviso "catálogo sin conexión vence a las…" con la hora del servidor y el tiempo restante estimado |

### 5.4 Cierre del pedido: seis conceptos separados (RN-ORD-16)

| Concepto | Dato | Se cumple cuando | Quién lo produce |
|---|---|---|---|
| 1. Cuenta pagada | `orders.payment_status = paid` | Saldo = 0 con pagos confirmados | Cajero |
| 2. Preparación completada | Todos los `kitchen_ticket_items` activos en `ready` (o sin preparación) | Cocina marcó listo | Cocina |
| 3. Entrega completada | Todos los `order_items` activos con `service_status = served` | El mesero entregó | Mesero (o entrega al cliente en para llevar/delivery) |
| 4. Cierre operativo | `orders.lifecycle_status = closed` | Se cumplen **1 y 3** (y por tanto 2) | Sistema, al ocurrir lo último de ambos |
| 5. Liberación de mesa | `table_sessions.status = closed` y mesa `needs_cleaning` | Todos los pedidos de la sesión están cerrados | Sistema |
| 6. Limpieza de mesa | `cleaning_status = done` y mesa `available` | El personal confirma | Mesero o ayudante |

Comportamientos derivados:

- Si el cliente **paga antes de recibir todo** (cuenta pagada, entrega pendiente): se emite el comprobante, el pedido sigue `open` y la mesa `occupied` con la marca "cobrada · entrega pendiente"; al servir el último ítem el sistema cierra el pedido y la mesa.
- Si **se entrega antes de pagar**: el pedido sigue `open` hasta el pago.
- Los pedidos QR y de salón siguen este flujo; en **para llevar y delivery** la "entrega completada" es la entrega al cliente o al repartidor.
- Si todos los ítems se anulan antes del pago, el pedido pasa a `cancelled`, no a `closed`.

### Criterios de aceptación (pedidos)

| ID | Criterio |
|---|---|
| AC-ORD-01 | **Dado** dos meseros que abren la mesa 5 al mismo tiempo, **cuando** ambos envían, **entonces** uno abre la sesión y el otro recibe `409` con el nombre del primero; no existen dos sesiones. |
| AC-ORD-02 | **Dado** un envío a cocina con pérdida de respuesta, **cuando** el cliente reintenta con la misma `Idempotency-Key`, **entonces** se crea una sola ronda y un solo conjunto de tickets. |
| AC-ORD-03 | **Dado** un ítem en `preparing`, **cuando** se anula con autorización, **entonces** el ticket muestra la cancelación, se registra una merma y el stock **no** vuelve. |
| AC-ORD-04 | **Dado** un ítem en `sent`, **cuando** se anula con autorización, **entonces** el stock se revierte y cocina confirma la cancelación. |
| AC-ORD-05 | **Dado** un producto que se agota con una línea sin enviar, **cuando** el mesero intenta enviar, **entonces** se rechaza esa línea con `product_sold_out` y el resto puede enviarse. |
| AC-ORD-06 | **Dado** un pedido con un ítem `ready` y otro `preparing`, **cuando** se consulta, **entonces** `lifecycle_status = open`, `payment_status` es independiente, cada ítem muestra su preparación desde `kitchen_ticket_items` y `order_items` no contiene otro estado de preparación. |
| AC-ORD-07 | **Dado** dos usuarios que editan el mismo pedido, **cuando** el segundo envía con una `version` vieja, **entonces** recibe `409` y el estado actual. |
| AC-ORD-08 | **Dado** una cuenta pagada por completo con un ítem aún sin servir, **cuando** se registra el último pago, **entonces** se emite el comprobante, el pedido sigue `open`, la mesa muestra "cobrada · entrega pendiente" y al servir el último ítem se cierra el pedido y la mesa pasa a `needs_cleaning`. |
| AC-ORD-09 | **Dado** una cancelación solicitada con cocina en `received`, **cuando** la estación confirma `already_started = false`, **entonces** se revierte el consumo; **y cuando** confirma `true` o no confirma en `void_ack_timeout`, **entonces** se registra merma y no se revierte. |
| AC-ORD-10 | **Dado** una comanda en cola de 3 ítems donde uno se agotó y otro cambió de precio, **cuando** se procesa con un arrendamiento vigente, **entonces** el servidor devuelve resultados por línea, crea ronda solo con los aceptados, cobra el menor entre el precio mostrado y el vigente y el dispositivo no mostró "enviada" antes de la respuesta. |
| AC-ORD-11 | **Dado** una comanda en cola cuya sesión de mesa se cerró, **cuando** se procesa, **entonces** se rechaza completa y vuelve al mesero como borrador. |
| AC-ORD-12 | **Dado** una comanda cuyo arrendamiento venció antes de recibirse, **cuando** se procesa, **entonces** sus líneas quedan `pending_review`, el mesero puede liberarlas a cocina, y el cobro del pedido se rechaza hasta resolver el precio. |
| AC-ORD-13 | **Dado** un dispositivo con el reloj adelantado o atrasado y una comanda con precio alterado, **cuando** se procesa, **entonces** el resultado no cambia por el reloj y la línea con precio no admisible queda en revisión. |
| AC-ORD-14 | **Dado** un precio vigente superior al mostrado, **cuando** se resuelve una línea en revisión sin autorización, **entonces** no se cobra el precio superior. |

## 6. Cocina (RN-KDS)

| ID | Regla |
|---|---|
| RN-KDS-1 | Cada estación ve solo los ítems asignados a ella; el pedido original se conserva y el avance global se calcula de todos los tickets |
| RN-KDS-2 | Transiciones por ítem sobre `kitchen_ticket_items.status` (**única fuente**): `pending → received → preparing → ready`; `cancelled` por anulación autorizada. Las demás se rechazan con `409 invalid_transition`. La transición se aplica con `UPDATE … WHERE status = <anterior>` |
| RN-KDS-3 | Un ítem `ready` puede devolverse a `preparing` solo con permiso `kds.item.revert` y queda auditado |
| RN-KDS-4 | El estado del ticket **se deriva** de sus ítems (vista) y el pedido global está "listo" cuando todos sus ítems activos están `ready`. No hay una columna de estado de ticket que pueda contradecirlos |
| RN-KDS-5 | Marcar un ítem `ready` notifica al mesero responsable (evento `item.ready`); el mesero ve avisos de "listo parcial" y "pedido completo" |
| RN-KDS-6 | Tiempos objetivo configurables por estación y por producto (`target_minutes`). Un ticket sobre el objetivo se marca **atrasado**; el color y el sonido siguen la configuración |
| RN-KDS-7 | Cancelaciones y modificaciones llegan a cocina como alerta destacada. El ticket no desaparece hasta la **confirmación operativa del cambio** (`kitchen_ticket_changes.acked_at`), que es distinta del `ack` técnico del mensaje (TIEMPO_REAL §5.1). La recepción del ticket también es una acción operativa (`receive`), no un efecto de que se haya mostrado en pantalla |
| RN-KDS-8 | La prioridad de un ticket solo la sube un gerente o el sistema por regla (atraso, cliente con alergia) |
| RN-KDS-9 | Alergias y observaciones se muestran siempre; no pueden ocultarse |
| RN-KDS-10 | Cocina no tiene acceso a importes de venta ni a caja |

## 7. Pagos y comprobantes (RN-PAG)

```mermaid
stateDiagram-v2
  [*] --> unpaid
  unpaid --> partially_paid: pago parcial
  partially_paid --> partially_paid: pago parcial
  partially_paid --> paid: saldo 0
  unpaid --> paid: pago total
  paid --> partially_refunded: reembolso parcial autorizado
  paid --> refunded: reembolso total autorizado
```

| ID | Regla |
|---|---|
| RN-PAG-1 | El monto aplicado a un pedido **nunca supera el saldo** (`total - paid_total`). La verificación se hace dentro de la transacción con `SELECT … FOR UPDATE` del pedido |
| RN-PAG-2 | Definiciones por pago: `amount` (importe aplicado al saldo del pedido), `tip_amount` (propina, aparte), `tendered` (efectivo entregado por el cliente) y `change_given` (cambio devuelto). En efectivo: `tendered − change_given = amount + tip_amount`. El cambio **no** es un ingreso ni un gasto: es la parte de lo entregado que se devuelve. Un excedente que el cliente deja se registra como `tip_amount`, nunca como sobrepago |
| RN-PAG-3 | Métodos de pago: efectivo, tarjeta, transferencia, QR y otros configurables por tenant y sucursal. **Tarjeta, transferencia y QR son registro manual**: el sistema no verifica con el banco (A-13); se guarda referencia y quién registró |
| RN-PAG-4 | Se pueden combinar varios métodos en un pedido |
| RN-PAG-5 | División de cuenta: por productos, por cantidades, por personas (partes iguales) o por porcentajes. Cada pago guarda su asignación (`payment_allocations`) y la suma de asignaciones por pago debe igualar su monto |
| RN-PAG-6 | Cobrar dos veces el mismo pedido es imposible por: bloqueo, saldo recalculado y `Idempotency-Key`. Un segundo intento con la misma clave devuelve el mismo resultado; con otra clave y saldo 0, devuelve `409 order_already_paid` |
| RN-PAG-7 | Anular un pago exige `payment.void.authorize` (PIN de supervisor) y motivo. **En la misma sesión de caja abierta**, el pago pasa a `voided`, el saldo se restablece y, si fue en efectivo, el dinero se considera devuelto en el acto (queda excluido del efectivo esperado). **Si la sesión ya cerró**, no se anula: se registra un reembolso (RN-PAG-9) |
| RN-PAG-8 | Descuentos: hasta el tope configurado los aplica un cajero o gerente; sobre el tope, cortesías y descuentos totales requieren autorización. El descuento se guarda con motivo y se refleja en el total antes del cobro |
| RN-PAG-9 | Reembolso/devolución: se solicita, se autoriza con PIN y se registra en `refunds` con su **método de devolución** (`cash`, `card`, `qr`, `transfer`, `other`). Nunca se modifica una caja cerrada. Un reembolso no puede exceder lo cobrado menos lo ya reembolsado. **Solo el reembolso en efectivo afecta el efectivo esperado** (RN-PAG-16) |
| RN-PAG-10 | Un pago registrado durante una pérdida de conexión se **reintenta** con la misma clave; hasta que el servidor confirme, la interfaz muestra "pendiente de confirmar" y no permite registrar otro cobro del mismo monto sin advertencia |
| RN-PAG-11 | Comprobante interno: se emite al cerrar el cobro (con o sin NIT/CI del cliente). Numeración por sucursal y serie, correlativa y sin reutilización (P-19). Reimprimir genera "COPIA" y registro. Anular un comprobante requiere autorización y motivo; el número queda anulado, no libre |
| RN-PAG-12 | Todo comprobante muestra la leyenda "Comprobante interno — no válido como documento fiscal" (RN-GEN-10) |
| RN-PAG-13 | El tenant mantiene su propio mecanismo de facturación fiscal mientras no exista integración (A-06) |
| RN-PAG-14 | Propinas se guardan separadas de la venta y no entran en el total del pedido; se reportan aparte |
| RN-PAG-15 | Distinción de conceptos: **venta** (pedido), **cobro** (pago), **compra** (compras), **gasto** (gastos), **retiro de caja**, **pago a proveedor**, **ingreso de efectivo** y **ganancia estimada** son entidades distintas. El total de ventas nunca se presenta como ganancia neta |
| RN-PAG-16 | **Reembolso por método** (en el MVP todos son registros manuales; el sistema no mueve dinero por el banco): |
| | • `cash`: sale dinero del cajón. Exige sesión de caja **abierta** y crea `cash_movements(refund_cash_out)`; reduce el efectivo esperado. Si no hay caja abierta, no puede reembolsarse en efectivo (se usa otro método o se abre caja). • `card`, `qr`, `transfer`, `other`: el dinero sale por un medio ajeno al cajón; se registra con referencia y quién lo ejecutó; **no** crea movimiento de caja ni altera el efectivo esperado. • El método de devolución puede diferir del método de cobro (p. ej. pagó en efectivo y se devuelve por transferencia). |
| RN-PAG-17 | **Venta, cobro y movimiento físico son tres cosas**: la *venta* es el pedido (`orders.total`, base devengada); el *cobro* es el pago confirmado (`payments`, cualquier método); el *movimiento físico de dinero* es lo que entra o sale del cajón (cobros en efectivo, `cash_movements`, reembolsos en efectivo). Los reportes de ventas usan pedidos; los de caja usan movimientos físicos; los de cobros por método usan pagos |
| RN-PAG-18 | División de cuenta: reglas en MODELO_DATOS (restricciones de `payment_allocations`): un modo por pedido, asignaciones que suman exactamente el pago, sin exceder ítems ni porcentajes, reparto en centavos enteros con el resto a las primeras partes |

## 8. Caja (RN-CAJ)

```mermaid
stateDiagram-v2
  [*] --> open: abrir con efectivo inicial
  open --> closing: iniciar cierre (conteo)
  closing --> open: cancelar cierre
  closing --> closed: confirmar conteo
  closed --> [*]
```

| ID | Regla |
|---|---|
| RN-CAJ-1 | Una caja física tiene una sola sesión abierta (`UNIQUE` parcial). Varios cajeros pueden operar cajas distintas a la vez |
| RN-CAJ-2 | Abrir exige un **conteo de apertura por denominación** (`cash_counts` + `cash_count_lines`); su total es el fondo inicial. Si difiere del fondo sugerido por más del umbral, requiere autorización. Se verifica que la sesión anterior de esa caja esté cerrada |
| RN-CAJ-3 | Cada pago, ingreso, retiro, gasto autorizado y reembolso se asocia a **la sesión abierta** de la caja en que se registra. No se puede registrar sin sesión abierta |
| RN-CAJ-4 | **Efectivo esperado** (fórmula única, ver tabla debajo): `opening_float + cobros en efectivo (amount) + propinas en efectivo + ingresos − retiros − gastos en efectivo − reembolsos en efectivo − entregas de propina ± ajustes`. El cambio no se resta aparte porque `amount + tip_amount` ya es lo recibido neto |
| RN-CAJ-5 | Al iniciar el cierre la sesión pasa a `closing`: no acepta pagos nuevos. El cajero declara el efectivo contado **por denominación** (`cash_counts` de cierre); `counted_cash` es la suma de las líneas y `difference = counted_cash − expected_cash` |
| RN-CAJ-6 | Si `|difference|` supera la tolerancia (configurable), el cierre necesita `cash.close.difference.authorize`. La diferencia queda registrada, no se oculta |
| RN-CAJ-7 | **No se puede cerrar** si existen aprobaciones pendientes asociadas a la sesión (reembolsos, anulaciones) o pagos sin confirmar. Las cuentas abiertas con saldo **no** bloquean el cierre: se muestran en una lista y pasan a la siguiente sesión |
| RN-CAJ-8 | Una vez `closed` la sesión es inmutable. Correcciones posteriores se hacen en la sesión vigente con referencia a la anterior |
| RN-CAJ-9 | Reporte X: consulta parcial sin cerrar. Reporte Z: resumen definitivo del cierre; no es un documento fiscal |
| RN-CAJ-10 | Un cajero cierra su propia caja; un gerente o encargado puede cerrar cualquiera con motivo |
| RN-CAJ-11 | El cierre queda en la bitácora con usuario de apertura, usuario de cierre, importes y diferencia |
| RN-CAJ-12 | Con la suscripción `restricted` o `suspended`, el cierre sigue permitido (RN-SUB-6) |
| RN-CAJ-13 | El conteo por denominación solo admite denominaciones de la moneda del tenant (`currency_denominations`), cantidades no negativas y subtotales calculados por el servidor. Se edita hasta finalizar y luego es inmutable |
| RN-CAJ-14 | Las fórmulas de la tabla siguiente son las únicas aceptadas; reportes X y Z y la interfaz las leen del servidor, no las recalculan |

### Fórmulas de caja (RN-CAJ-4)

| Concepto | Definición | Fuente |
|---|---|---|
| Fondo inicial | Suma del conteo de apertura | `cash_counts(opening)` |
| Cobros en efectivo | Σ `amount` de `payments` con método efectivo y `status = confirmed` de la sesión | `payments` |
| Propinas en efectivo | Σ `tip_amount` de esos mismos pagos | `payments` |
| Importe entregado por el cliente | Σ `tendered` (informativo) | `payments` |
| Cambio | Σ `change_given` (informativo); se cumple `Σ tendered − Σ change = cobros + propinas` | `payments` |
| Ingresos de efectivo | Σ `cash_movements(cash_in)` | `cash_movements` |
| Retiros | Σ `cash_movements(cash_out)` | `cash_movements` |
| Gastos pagados con efectivo de la caja | Σ `cash_movements(expense)` | `cash_movements` |
| Entrega de propinas al personal | Σ `cash_movements(tip_payout)` | `cash_movements` |
| Reembolsos en efectivo | Σ `cash_movements(refund_cash_out)` | `cash_movements` |
| Ajustes | Σ con signo de `cash_movements(adjustment)` | `cash_movements` |
| **Efectivo esperado** | `fondo + cobros_efectivo + propinas_efectivo + ingresos − retiros − gastos − entregas_propina − reembolsos_efectivo ± ajustes` | calculado al cerrar y guardado |
| Efectivo contado | Suma del conteo de cierre | `cash_counts(closing)` |
| **Diferencia** | `contado − esperado` (positiva = sobrante, negativa = faltante) | calculado |

Lo que **no** entra en el efectivo esperado: pagos con tarjeta, QR o transferencia (aparecen en el reporte por método, sin conteo), reembolsos por medios distintos del efectivo, y los pagos anulados dentro de la misma sesión.

**Ejemplo comprobable.** Fondo 1.000. Pago A en efectivo: amount 200, propina 20, entregó 250, cambio 30 (250 − 30 = 220). Pago B en efectivo: amount 100, entregó 100. Pago C por QR: 80 (no cuenta). Ingreso 50. Retiro 300. Gasto en efectivo 40. Reembolso en efectivo 25. Entrega de propinas 20. Esperado = 1.000 + 200 + 20 + 100 + 50 − 300 − 40 − 25 − 20 = **985**. Si se cuentan 983, la diferencia es **−2**.

### Criterios de aceptación (caja y pagos)

| ID | Criterio |
|---|---|
| AC-CAJ-01 | **Dado** una cuenta de Bs 280, **cuando** el cajero cobra Bs 200 en efectivo y Bs 80 por QR, **entonces** el pedido queda `paid` y la caja suma solo los Bs 200 en efectivo esperado. |
| AC-CAJ-02 | **Dado** una cuenta cobrada, **cuando** se envía un segundo cobro por el total con otra clave, **entonces** se rechaza con `409 order_already_paid`. |
| AC-CAJ-03 | **Dado** un cobro enviado y la respuesta perdida, **cuando** el dispositivo reintenta con la misma clave, **entonces** hay un solo pago. |
| AC-CAJ-04 | **Dado** un conteo con diferencia mayor a la tolerancia, **cuando** el cajero confirma, **entonces** pide PIN de supervisor y deja la diferencia registrada. |
| AC-CAJ-05 | **Dado** un reembolso pendiente de aprobación, **cuando** se intenta cerrar la caja, **entonces** el cierre se rechaza indicando el pendiente. |
| AC-CAJ-06 | **Dado** una caja en `closing`, **cuando** otro dispositivo intenta cobrar en ella, **entonces** recibe `409 session_closing`. |
| AC-CAJ-07 | **Dado** una cuenta con saldo en una caja que cierra, **cuando** se cierra, **entonces** la cuenta sigue abierta y se cobra en la siguiente sesión. |
| AC-CAJ-08 | **Dado** una división de Bs 100 en 3 personas, **cuando** se calcula, **entonces** las partes suman exactamente Bs 100 (los centavos sobrantes se asignan de a uno a las primeras partes en orden). |
| AC-CAJ-09 | **Dado** el ejemplo de las fórmulas de caja, **cuando** se cierra con 983, **entonces** el esperado es 985, la diferencia −2 y los pagos por QR no alteran el esperado. |
| AC-CAJ-10 | **Dado** un reembolso por transferencia de un cobro en efectivo, **cuando** se registra, **entonces** el efectivo esperado no cambia y existe un `refund` sin `cash_movement`. |
| AC-CAJ-11 | **Dado** un reembolso en efectivo y ninguna caja abierta, **cuando** se intenta, **entonces** se rechaza y se ofrece otro método o abrir caja. |
| AC-CAJ-12 | **Dado** un conteo de cierre con denominaciones que no existen en la moneda del tenant, **cuando** se guarda, **entonces** se rechaza. |

## 9. Inventario y recetas (RN-INV)

| ID | Regla |
|---|---|
| RN-INV-1 | Todo cambio de existencias es un `stock_movement` de solo inserción con fecha, usuario, motivo, cantidad con signo y origen. El saldo (`stock_balances`) se actualiza en la misma transacción |
| RN-INV-2 | **Consumo por venta**: al enviar un ítem a cocina se descuentan los ingredientes de la **receta vigente** (`sale_out`), más los modificadores con ingrediente asociado, **dentro de la misma transacción** del envío (manejador síncrono, P-31). El movimiento guarda la versión de receta usada. Si el producto no tiene receta o falta una conversión de unidad, el envío **no se bloquea**: `order_items.consumption_status = skipped`, se registra una alerta y una tarea de revisión |
| RN-INV-3 | Las devoluciones de stock siguen la **etapa real de preparación** (RN-ORD-7, RN-ORD-17): cocina `pending` → `return_in` inmediato; cocina `received` → según la confirmación de cocina (`already_started`) o merma si no confirma; `preparing`/`ready` → merma sin reversa; servido → devolución por RN-INV-4. Cada reversa referencia el movimiento original (`reverses_movement_id`) |
| RN-INV-4 | Las devoluciones de producto servido no regresan ingredientes automáticamente; el encargado decide si es merma |
| RN-INV-5 | **Unidades**: toda cantidad se convierte a la unidad base del ingrediente con `unit_conversions`; si no existe conversión entre la unidad de la receta y la base, la receta no puede guardarse. Las conversiones entre dimensiones distintas (masa↔volumen) solo existen si se definen para ese ingrediente |
| RN-INV-6 | Cálculos con `Decimal`; el redondeo se aplica al final de la línea (4 decimales para cantidades, 2 para dinero) |
| RN-INV-7 | Modificar una receta crea una versión nueva; los consumos pasados conservan la versión que usaron |
| RN-INV-8 | Stock mínimo y alerta: al cruzar el mínimo se emite `stock.low` una vez (histéresis) |
| RN-INV-9 | Stock negativo: configurable por almacén (`allow_negative`). Por defecto se permite con alerta (O-05) para no frenar el servicio; el saldo negativo genera una tarea de revisión |
| RN-INV-10 | Reservas de stock: el envío a cocina descuenta directamente; no hay reserva previa en el MVP. Si se activa la reserva para canales QR o delivery, se hará con `reserved` en `stock_balances` y se liberará al cancelar |
| RN-INV-11 | Conteo físico: el encargado ingresa lo contado; la diferencia con el saldo genera un `stock_adjustment` con motivo. Si el valor supera el umbral, requiere autorización |
| RN-INV-12 | Mermas con tipo (vencido, dañado, preparación, anulación tras preparar, otro) y valorizadas al costo promedio |
| RN-INV-13 | Transferencia entre almacenes: cabecera `stock_transfers` y **líneas** `stock_transfer_lines` (ingrediente, unidad, `qty_sent`, `qty_received`, diferencia, movimientos y ajuste asociados). Enviar crea `transfer_out` en el origen; recibir crea `transfer_in` en el destino por la cantidad **recibida**; una diferencia crea un `stock_adjustment` (con aprobación si supera el umbral). Entre sucursales, ambos almacenes son del mismo tenant y se exigen permisos en ambas. Lo "en tránsito" es lo enviado y aún no recibido |
| RN-INV-14 | Las cajas y los inventarios **no se mezclan** entre sucursales |
| RN-INV-15 | Si el módulo `inventory` no está activo, los eventos de venta no generan movimientos (RN-MOD-4) |
| RN-INV-16 | El costo promedio ponderado se actualiza solo con entradas de compra y transferencias entrantes; las salidas usan el costo promedio vigente |

## 10. Compras y proveedores (RN-COM)

| ID | Regla |
|---|---|
| RN-COM-1 | Estados de la orden de compra: `draft`, `sent`, `partially_received`, `received`, `cancelled` |
| RN-COM-2 | Recepción **parcial**: solo las cantidades recibidas generan entrada de stock; la orden queda `partially_received` hasta completar o cerrarse con motivo |
| RN-COM-3 | Se puede rechazar parte de lo recibido (`rejected_qty`) con motivo; no entra al stock |
| RN-COM-4 | Cantidad recibida mayor a la pedida: requiere confirmación; se anota la diferencia |
| RN-COM-5 | Los pagos a proveedores (`supplier_payments`) son independientes de los cobros a clientes y se reportan como egresos. Siguen `proposed → approved → paid` con tres membresías distintas (SoD-14) |
| RN-COM-6 | Una orden recibida no se edita; se corrige con un ajuste o un reverso |
| RN-COM-7 | Los documentos del proveedor (factura, remito) son adjuntos y referencias; el sistema no los valida contra ninguna entidad externa |

## 11. Reservas y lista de espera (RN-RES)

| ID | Regla |
|---|---|
| RN-RES-1 | No pueden existir dos reservas activas de la misma mesa con rangos de tiempo solapados (restricción de exclusión). Una solicitud concurrente pierde con `409 slot_taken` |
| RN-RES-2 | La duración por defecto (`reservation_default_minutes`, sugerido 90) y la tolerancia de llegada (`reservation_grace_minutes`, sugerido 15) son configurables por sucursal |
| RN-RES-3 | La mesa se asigna por capacidad (`capacity_min ≤ personas ≤ capacity_max`) o se unen mesas |
| RN-RES-4 | Cliente tarde: pasada la tolerancia, la reserva pasa a `no_show` solo por acción del personal o regla configurada; la mesa vuelve a estar disponible |
| RN-RES-5 | Reprogramar = validar nuevo horario y liberar el anterior en una sola transacción |
| RN-RES-6 | Cancelar libera la mesa y puede ofrecerse a la lista de espera |
| RN-RES-7 | Extender una estancia valida que no choque con la siguiente reserva; si choca, avisa al gerente |
| RN-RES-8 | Registrar llegada y sentar crea la sesión de mesa y marca la reserva `seated` |
| RN-RES-9 | Las confirmaciones automáticas por mensajería son funcionalidad futura (O-08) |

## 12. Delivery y para llevar (RN-DEL)

| ID | Regla |
|---|---|
| RN-DEL-1 | El costo de envío se calcula por zona (`delivery_zones`) y pedido mínimo; se agrega al total como cargo |
| RN-DEL-2 | Estados: `received → confirmed → preparing → ready → on_the_way → delivered`, o `cancelled`. Paralelos al estado del pedido, no sustitutos |
| RN-DEL-3 | Solo repartidores propios en v1. Asignarlo notifica y registra |
| RN-DEL-4 | Para llevar: hora estimada de recojo y estado de entrega |
| RN-DEL-5 | Pagos de delivery se registran como cualquier otro (efectivo contra entrega, QR, transferencia) |
| RN-DEL-6 | Plataformas externas (PedidosYa, Uber Eats, Rappi) son futuro; no existen canales activos (A-13) |

## 13. Clientes y fidelización (RN-CRM)

| ID | Regla |
|---|---|
| RN-CRM-1 | Los clientes pertenecen al tenant y no se comparten entre tenants |
| RN-CRM-2 | El consentimiento de comunicación se guarda con fecha y origen; sin consentimiento no se envían promociones |
| RN-CRM-3 | Puntos: acumulación por monto cobrado según regla configurable; canje validado en el servidor; cada movimiento es un registro (`loyalty_transactions`) |
| RN-CRM-4 | Los niveles y beneficios son configurables; no existe un esquema fijo |

## 14. Gastos (RN-GAS)

| ID | Regla |
|---|---|
| RN-GAS-1 | Un gasto tiene categoría, importe, fecha, sucursal, adjunto opcional y **tres actos distintos**: registrar (`pending`), aprobar (`approved`) y pagar (`paid`), cada uno por una membresía diferente (SoD-14) |
| RN-GAS-2 | Gasto ≠ compra de inventario ≠ retiro de caja. Un gasto pagado desde la caja genera un `cash_movement(expense)` asociado |
| RN-GAS-3 | Todo gasto requiere aprobación, salvo los de monto inferior al umbral configurable `expense_auto_approve_limit` (por defecto 0: nada se aprueba solo). Quien registra no aprueba y quien aprueba no paga |
| RN-GAS-4 | No hay lectura automática de documentos (OCR): funcionalidad no aprobada (O-16) |

## 15. Auditoría y trazabilidad (RN-AUD)

| ID | Regla |
|---|---|
| RN-AUD-1 | Se registran los eventos de SEGURIDAD §8.1; el registro y la operación ocurren en la **misma transacción**: si la auditoría falla, la operación se revierte |
| RN-AUD-2 | Los registros no se editan ni se eliminan desde la aplicación |
| RN-AUD-3 | No se afirma inmutabilidad criptográfica (A-14) |

## 16. Casos excepcionales

| # | Situación | Comportamiento esperado | Permisos | Validación / respuesta | Auditoría |
|---|---|---|---|---|---|
| E-01 | Dos meseros abren la misma mesa | Gana el primero; el segundo ve quién la tiene | Mesero | `409 table_already_open` | Intento rechazado |
| E-02 | Pedido modificado tras llegar a cocina | Cambio = ronda o cancelación; cocina ve "MODIFICADO" y confirma | Mesero solicita; gerente autoriza si cancela | RN-ORD-5 | Sí |
| E-03 | Producto cancelado con preparación iniciada | Se registra merma; stock no vuelve | Gerente autoriza | RN-ORD-7 | Sí |
| E-04 | Producto se agota tras agregarse | Bloquea el envío de esa línea | Cocina, gerente | `409 product_sold_out` | Marca de agotado |
| E-05 | Segunda ronda | Misma cuenta, nuevo ticket | Mesero | RN-ORD-2 | Evento de pedido |
| E-06 | Pedido parcialmente preparado | Estados independientes por ítem | — | RN-KDS-4 | — |
| E-07 | Mesero pierde conexión al enviar | Si no hay respuesta, la comanda queda `En cola` y se reintenta con la misma clave; nunca se muestra como enviada hasta la respuesta del servidor | Mesero | RN-OFF-1…10 | — |
| E-08 | Pago mixto efectivo + QR | Dos pagos, un pedido | Cajero | RN-PAG-4 | Sí |
| E-09 | Cuenta dividida | Asignaciones por producto, persona o porcentaje | Cajero | RN-PAG-5 | Sí |
| E-10 | Cobro doble | Rechazo del segundo | Cajero | RN-PAG-6 | Intento |
| E-11 | Pago registrado y el dispositivo cae | Estado "pendiente de confirmar"; reintento idempotente | Cajero | RN-PAG-10 | Sí |
| E-12 | Cajero cancela una operación | Anulación con motivo y autorización | Autoriza gerente | RN-PAG-7 | Sí |
| E-13 | Diferencia de efectivo | Se registra; sobre tolerancia exige autorización | Gerente | RN-CAJ-6 | Sí |
| E-14 | Cerrar caja con pendientes | Se rechaza si hay aprobaciones o pagos sin confirmar | Cajero | RN-CAJ-7 | Intento |
| E-15 | Compra recibida parcialmente | Entra solo lo recibido | Encargado | RN-COM-2 | Sí |
| E-16 | Venta cancelada con ingredientes usados | No hay reversa; hay merma | Gerente | RN-INV-3 | Sí |
| E-17 | Receta modificada | Nueva versión; histórico intacto | Encargado | RN-INV-7 | Sí |
| E-18 | Producto desperdiciado | Merma tipificada y valorizada | Encargado | RN-INV-12 | Sí |
| E-19 | Transferencia entre sucursales | Salida, tránsito, recepción, ajuste de diferencias | Ambos encargados | RN-INV-13 | Sí |
| E-20 | Inventario real distinto del registrado | Conteo y ajuste con motivo | Encargado; gerente sobre umbral | RN-INV-11 | Sí |
| E-21 | Dos clientes piden la misma mesa y hora | La segunda solicitud falla | Recepcionista | `409 slot_taken` | Intento |
| E-22 | Cliente llega tarde | Espera hasta tolerancia; luego `no_show` | Recepcionista | RN-RES-4 | Sí |
| E-23 | Reserva cancelada | Se libera la mesa | Recepcionista | RN-RES-6 | Sí |
| E-24 | Se extiende la permanencia | Se valida contra la siguiente reserva | Gerente | RN-RES-7 | Sí |
| E-25 | Se unen dos mesas | Una sesión con dos mesas | Gerente | RN-MES-4 | Sí |
| E-26 | Suscripción vence | Gracia → restringido | Automático | RN-SUB-3 a 6 | Cambio de estado |
| E-27 | Se suspende un restaurante | Solo exportar y cerrar lo pendiente | Superadmin | RN-SUB-11 | Con motivo |
| E-28 | Cambia de plan | Validación de límites | Superadmin | RN-SUB-13 | Sí |
| E-29 | Agrega sucursales | Límite del plan o add-on | Propietario solicita | RN-SUB-14 | Sí |
| E-30 | Un administrador pierde acceso | Sesiones revocadas; otro propietario o el superadmin restablece | Propietario | SoD-6 | Sí |
| E-31 | Usuario "eliminado" | Se desactiva; sus registros conservan su nombre | Administrador | RN-GEN-9 | Sí |
| E-32 | Acceso a otra empresa | `404` y evento de seguridad | — | ISO-06 | Alerta |
| E-33 | Pérdida de conexión del KDS | La pantalla muestra "sin conexión"; al volver, reanuda por cursor | — | TIEMPO_REAL §6 | — |
| E-34 | Cierre de turno con mesas abiertas | Las mesas siguen; el turno siguiente las asume | Cajero | RN-CAJ-7 | Lista |
| E-35 | QR con token vencido | Rechazo y solicitud de nuevo escaneo | Cliente | ISO-14 | Evento |
| E-36 | Precio cambia mientras la comanda está en cola | Verificada contra el catálogo descargado: se cobra el menor; no verificable → en revisión | Mesero, supervisor | RN-OFF-4, RN-OFF-11 | Sí |
| E-37 | Mesa modificada por otro empleado mientras había comanda en cola | Según RN-OFF-6: aceptada, a revisar o rechazada | Mesero, supervisor | RN-OFF-6 | Sí |
| E-38 | Producto agotado durante la desconexión | Línea rechazada, el resto aceptado | Mesero | RN-OFF-5 | Marca de agotado |
| E-39 | Solo hay un supervisor y es quien solicita la anulación | No se autoapruebe salvo política configurada; aprobación remota por otra sesión con permiso | Supervisor, propietario | MATRIZ SoD-1/SoD-12 | Sí, severidad alta |
| E-40 | Reembolso por transferencia | No toca el efectivo del cajón | Gerente autoriza | RN-PAG-16 | Sí |
| E-41 | Cuenta pagada y entrega pendiente | Pedido abierto hasta servir el último ítem | Mesero | RN-ORD-16 | Sí |
| E-42 | Cancelación con cocina que ya empezó sin marcarlo | La cocina lo declara en su confirmación y se registra merma | Cocina | RN-ORD-7 | Sí |

## 17. Parámetros configurables (valores propuestos)

| Parámetro | Alcance | Valor propuesto | Estado |
|---|---|---|---|
| `grace_days` | Política / suscripción | 7 | **Aprobado** (A-08) |
| `notice_days` | Política | 15, 7, 3, 1 | Propuesto |
| `discount_limit_pct` (sin PIN) | Sucursal | 5 | Propuesto (O-10) |
| `cash_difference_tolerance` | Sucursal | 0 (cualquier diferencia se registra) y umbral de PIN a definir | Abierto (O-10) |
| `stock_adjust_threshold` | Tenant | Por definir | Abierto |
| `tip_suggested_pct` | Sucursal | 10 | Propuesto (O-10) |
| `reservation_default_minutes` | Sucursal | 90 | Propuesto |
| `reservation_grace_minutes` | Sucursal | 15 | Propuesto |
| `reservation_hold_minutes` | Sucursal | 30 | Propuesto |
| `service_mode` (asignada o compartida) | Sucursal | Asignada | Propuesto |
| `allow_negative_stock` | Almacén | Sí, con alerta | Propuesto (O-05) |
| `pin_length` | Tenant | 4 | Propuesto |
| `offline_queue_ttl` | Tenant | 12 h | Propuesto (O-21) |
| `offline_snapshot_ttl` | Tenant | 12 h (igual a `offline_queue_ttl`) | Propuesto (O-21) |
| `idempotency_retention` | Plataforma | 72 h (≥ `offline_queue_ttl` + 24 h) | Propuesto (P-27) |
| `restriction_cutoff_local` | Política de vencimiento | 04:00 local | Propuesto (P-29) |
| `void_ack_timeout` | Sucursal | 10 minutos | Propuesto |
| `ticket_receive_timeout` | Estación | Sin valor definido (alerta `ticket.unreceived`) | Abierto |
| `self_authorization_limit` | Tenant | 0 (desactivada) | Propuesto (O-19) |
| `approval_expiry` | Tenant | 10 minutos | Propuesto |
| `pin_lock_user_terminal` / `pin_lock_user_hour` / `pin_lock_terminal` | Tenant | 3 fallos → 5 min / 10 fallos por hora / 20 fallos en 10 min | Propuesto (P-26) |
