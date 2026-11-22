# Funcionamiento en tiempo real

Tecnología aprobada: Django Channels + WebSockets sobre Redis (A-02). Este documento define el modelo, los eventos, la recuperación de conexiones y los criterios de aceptación. Complementa ARQUITECTURA_TECNICA §7–§8 y MODELO_MULTI_TENANT §6.

## 1. Principios

1. **PostgreSQL es la fuente de verdad.** El WebSocket avisa que algo cambió; no transporta la única copia del dato. Cualquier cliente puede reconstruir su estado consultando la API.
2. **Nada se emite sin transacción confirmada** (outbox transaccional, P-04).
3. **Entrega al menos una vez**, por lo tanto los clientes deduplican por `event_id` y aplican por `version`.
4. **Aislamiento**: los canales llevan el tenant y la sucursal; el servidor decide a qué se suscribe cada conexión (MODELO_MULTI_TENANT §6).
5. **Degradación elegante**: si el tiempo real falla, la aplicación sigue funcionando por consulta periódica y muestra el estado de conexión.

### Alternativas evaluadas

| Opción | Uso en RestoOS |
|---|---|
| **WebSocket (Channels)** | Canal principal del personal (mesero, cocina, caja, administración): bidireccional y baja latencia |
| Server-Sent Events | Adecuado para el seguimiento del pedido por el cliente QR (solo servidor→cliente). En v1 se usa WebSocket también para QR con consulta periódica como respaldo; se puede cambiar sin tocar el dominio |
| Consulta periódica (polling) | Respaldo de todos los clientes cuando el socket cae; frecuencia baja y con *backoff* |
| Push web (PWA) | Avisos con la aplicación en segundo plano (p. ej. "pedido listo"); depende del navegador y del permiso del usuario (O-08) |
| Servicio de mensajería externo | Futuro (O-08) |

## 2. Arquitectura

```mermaid
flowchart LR
  subgraph Transacción
    S[Servicio de dominio] --> T[(Tablas de negocio)]
    S --> O[(outbox_events)]
  end
  O -->|tras COMMIT| D[Despachador]
  D --> CL[(Redis channel layer)]
  CL --> C1[Consumer instancia 1]
  CL --> C2[Consumer instancia 2]
  C1 --> W1[Mesero]
  C1 --> W2[Cocina]
  C2 --> W3[Caja]
  C2 --> W4[Admin]
  D -.respaldo.-> CEL[Tarea Celery de barrido]
```

| Elemento | Función |
|---|---|
| `outbox_events` | Se inserta en la misma transacción que el cambio. Una fila por canal. Clave `(tenant_id, stream_key, seq)`; `seq` **sin huecos y en orden de confirmación** por flujo sucursal + canal (§2.1–2.3) |
| Despachador | Un publicador por flujo (bloqueo consultivo) lee en orden y publica en Redis tras confirmar. Si Redis falla, los eventos **permanecen en PostgreSQL**; un barrido periódico los publica al recuperarse. **La reanudación de clientes no depende de Redis** (§6) |
| Channel layer | Redis; grupos por tenant, sucursal y canal |
| Consumer | Autentica, autoriza suscripciones, filtra por permiso, entrega al cliente |
| Cliente | Mantiene un cursor (`last_seq`) y aplica eventos por `version` |

### 2.1 Secuencia por flujo (corrección de `bigserial`)

**Problema.** Con un `bigserial` global el número se asigna al **insertar**, no al **confirmar**. La transacción A obtiene `seq = 100`, la B obtiene `101` y B confirma primero. Un consumidor que lee `seq > 99` ve el `101`, avanza su cursor a `101` y **omite para siempre** el `100` cuando A confirma. Además, ese `seq` es global y no "por tenant" como se describía.

**Solución (P-04).**

1. **El flujo es por sucursal y por canal** (`stream_key`): `b:<branch_id>:orders`, `b:<branch_id>:cash`, `b:<branch_id>:kds:<station_id>`, `b:<branch_id>:floor`, `b:<branch_id>:catalog`, `b:<branch_id>:inventory`, `b:<branch_id>:approvals`, `w:<membership_id>` (avisos personales) y `t` (nivel tenant). Un evento de dominio que interesa a varios canales genera **una fila por canal**, con el mismo `event_id` y una carga adaptada a ese canal (§2.2).
2. Cada flujo tiene un contador en `tenant_event_counters(tenant_id, stream_key, last_seq)`.
3. Al terminar el servicio de dominio, y **justo antes del `COMMIT`**, se reserva el rango con `UPDATE … SET last_seq = last_seq + n WHERE … RETURNING last_seq` y se insertan los `n` eventos. El `UPDATE` bloquea la fila del contador **hasta el `COMMIT`**.
4. Como ningún otro `UPDATE` del mismo flujo puede continuar hasta que esta transacción confirme, los números se asignan **en el mismo orden en que se confirma** y, si la transacción se revierte, el incremento también se revierte: **no hay huecos**.
5. Consecuencia: las filas visibles de un flujo forman siempre un **prefijo contiguo** (`1…N`). Un cursor `seq > N` nunca omite un evento, y un cliente que reciba `seq` no contiguo sabe con certeza que perdió un mensaje.

| Aspecto | Valor |
|---|---|
| Costo | Las transacciones que emiten eventos de la **misma sucursal** se serializan en el último instante de su ejecución. A 20 pedidos por minuto por sucursal el efecto es despreciable; se mide en pruebas de carga (fase 3) |
| Interbloqueos | El contador es **siempre el último bloqueo** que toma la transacción (ARQUITECTURA §7.3) |
| Varios eventos en una transacción | Se reserva un rango con un solo `UPDATE` |
| Aislamiento entre tenants | La clave incluye `tenant_id`; los flujos de tenants distintos nunca comparten contador ni grupo de difusión |
| Alternativa descartada | Leer con `bigserial` hasta un "horizonte de visibilidad" (`pg_snapshot_xmin`): sin contención pero complejo de operar con Django y PgBouncer. Se reevalúa solo si la contención se mide como problema |

**Publicación en orden.** El despachador toma, por flujo, un bloqueo consultivo transaccional (`pg_try_advisory_xact_lock`), lee `published_at IS NULL ORDER BY seq`, publica en el grupo de Redis y marca `published_at`. Si falla a mitad, el siguiente ciclo continúa desde el primer no publicado. Publicar dos veces es seguro porque los clientes deduplican por `event_id`.

**Efectos internos sin duplicados.** Los efectos críticos (descuento de stock, creación de tickets) **no** dependen del outbox: se ejecutan dentro de la misma transacción del servicio (ARQUITECTURA §3, P-31). El outbox solo alimenta clientes y notificaciones; los consumidores internos asíncronos usan `event_id` como clave de idempotencia (`UNIQUE(consumer, event_id)`).

**Retención.** `outbox_events` se conserva **72 h** (igual que `idempotency_keys`) y después se purga por funciones de `restoos_maintenance`; un cursor más antiguo recibe `needs_resync`.

### 2.2 Cursores y reanudación con eventos filtrados por canal

**Problema.** Si la secuencia fuera una sola por sucursal y cada consumidor recibiera solo parte de los eventos (la cocina no recibe los de caja), la pantalla de cocina vería `seq` 10, 13 y 14 y no podría distinguir "eventos que nunca debía recibir" de "eventos perdidos".

**Solución: el hueco solo se puede medir dentro del flujo que el consumidor realmente recibe.**

1. Cada **flujo** (sucursal + canal) tiene su propio contador y su propia secuencia contigua `1…N`. Los permisos se evalúan **al suscribirse al flujo**, no evento por evento: quien puede suscribirse a `kds:<estación>` recibe **todos** sus eventos, y quien no puede no recibe ninguno.
2. El encaminamiento (a qué canales va un evento y con qué carga) se decide **al emitirlo**, en el servidor. Un mesero con alcance propio recibe sus eventos por `w:<membership_id>`, no por un filtro posterior sobre `orders`.
3. Cada mensaje lleva `stream` y `seq`. El cliente mantiene **un cursor por flujo suscrito**. Un `seq` distinto de `último + 1` **dentro del mismo flujo** es un hueco real.
4. El servidor emite periódicamente un `stream_head {stream, seq}` (cada 20–30 s, junto con el latido). Si el cliente ve un `head` mayor que su cursor, sabe que perdió mensajes **al final** del flujo, donde ningún mensaje posterior revelaría el hueco.
5. **Reanudación**: el cliente envía el mapa de cursores `{ "b:3f2a:kds:parrilla": 1204, "w:91c": 77 }`. El servidor, por cada flujo, comprueba que el permiso sigue vigente y reenvía `seq > cursor` en orden desde PostgreSQL. Si el permiso ya no existe, responde `unsubscribed` para ese flujo y no envía nada.
6. **Alta de una suscripción nueva**: el servidor entrega el *snapshot* y el `seq` actual del flujo **en la misma transacción `REPEATABLE READ`** (las filas de datos y `tenant_event_counters` se leen con la misma vista), de modo que el cliente empieza en un punto consistente y no hay evento duplicado ni saltado entre snapshot y flujo en vivo.
7. **Cambios de permisos**: al perder un permiso se cierra la suscripción del flujo; al recuperarlo, el cliente reconsulta el snapshot y toma el `seq` vigente (no reproduce lo que ocurrió mientras no tenía acceso).
8. Ninguna fila de un flujo se entrega a una suscripción de otro tenant: la clave de lectura es `(tenant_id, stream_key)`.

| Caso | Resultado |
|---|---|
| La cocina recibe `kds:parrilla` 41, 42, 43 y no recibe nada de `cash` | Sin hueco: los eventos de caja pertenecen a otro flujo que la cocina nunca solicitó |
| La cocina recibe 41 y 43 | Hueco real en `kds:parrilla`: reanuda desde 41 |
| Se pierde el último mensaje (44) | El `stream_head` siguiente (44) lo delata |
| Un evento interesa a caja y cocina | Dos filas, `cash#n` y `kds:parrilla#m`, mismo `event_id`; el cliente deduplica por `event_id` si participa en ambos |

### 2.3 Orden de bloqueo de contadores e inicialización concurrente

Una transacción puede emitir eventos para varios flujos y por lo tanto necesita varios contadores.

1. **Orden determinista**: la transacción acumula los flujos que necesita, los **ordena por `stream_key` (comparación binaria)** y toma los contadores de uno en uno en ese orden, con una sentencia `SELECT … FOR UPDATE` por contador. No se usa `ORDER BY … FOR UPDATE` en una sola consulta porque PostgreSQL no garantiza el orden de bloqueo en ese caso. Todas las transacciones siguen el mismo orden, por lo que no hay interbloqueos entre contadores; los contadores siguen siendo el último bloqueo (ARQUITECTURA §7.3).
2. **Inicialización**: `INSERT INTO tenant_event_counters (tenant_id, stream_key, last_seq) VALUES (…, 0) ON CONFLICT DO NOTHING`, seguido de `SELECT … FOR UPDATE`. Si dos transacciones crean el mismo contador a la vez, la segunda espera a que la primera confirme o se revierta y continúa; ninguna crea dos filas ni salta un número. Si la primera se revierte, la segunda inserta.
3. **Preasignación**: los flujos conocidos se crean al crear la entidad que los origina (sucursal, estación, membresía), de modo que el camino caliente casi nunca inserta contadores.
4. **Varios eventos**: se reserva un rango por flujo con un solo `UPDATE … SET last_seq = last_seq + n RETURNING`.
5. **Recuperación sin pérdidas ni saltos**: dentro de un flujo, las filas confirmadas forman un prefijo contiguo. El publicador mantiene por flujo `published_through` (último `seq` publicado, solo avanza sobre un prefijo contiguo) y publica `seq` en orden; ante una caída continúa desde `published_through + 1`. Un lector que pide `seq > cursor` obtiene siempre un tramo contiguo, porque un `seq` mayor solo existe cuando todos los menores ya confirmaron (el bloqueo del contador se libera después de que la transacción es visible).
6. **Supuesto a demostrar**: el punto 5 depende de que la liberación del bloqueo ocurra después de la visibilidad del `COMMIT`; es el comportamiento documentado de PostgreSQL y se **verificará con la prueba de concurrencia AC-RT-11** (fase 1) en lugar de darlo por cierto.

## 3. Grupos y canales

Nombre: `t:{tenant_id}:b:{branch_id}:{canal}`; el servidor construye siempre el nombre.

| Canal (sufijo del flujo) | Contenido | Permiso mínimo para suscribirse |
|---|---|---|
| `floor` | Estado de mesas y sesiones | `floor.table.view` |
| `orders` | Pedidos y cuentas | `orders.order.view` |
| `kds.{station_id}` | Tickets de una estación | `kds.ticket.view` y asignación a la estación |
| `waiter.{membership_id}` | Avisos personales al mesero (ítem listo, mesa transferida) | La propia membresía |
| `cash` | Caja y pagos de la sucursal | `pos.cash.view` |
| `inventory` | Alertas de stock y agotados | `inventory.alert.view` |
| `catalog` | Disponibilidad ("agotado") y precios | `menu.catalog.view` |
| `approvals` | Cola de autorizaciones | `*.authorize` |
| `tenant` | Estado de suscripción y avisos administrativos | Roles de administración |
| `qr.{token}` | Seguimiento del pedido QR (solo lectura) | Token firmado |

## 4. Catálogo de eventos

Todos los eventos incluyen el sobre común (§5). La columna **Destinatarios** indica quién debe verlo; el servidor filtra además por sucursal.

| Evento | Se emite cuando | Destinatarios | Canal | Confirmación |
|---|---|---|---|---|
| `table.session_opened` | Se abre una mesa | Meseros, caja, gerente | `floor` | No |
| `table.status_changed` | Cambia el estado visible de una mesa | Meseros, caja, gerente, recepción | `floor` | No |
| `table.session_transferred` | Se transfiere una mesa | Mesero origen y destino, gerente | `floor`, `waiter.*` | No |
| `order.created` / `order.updated` | Crea o cambia un pedido | Mesero responsable, caja, gerente | `orders` | No |
| `order.round_sent` | Se envía una ronda | Cocina (por estación), mesero, caja | `orders`, `kds.*` | No |
| `ticket.created` | Nuevo ticket en una estación | Estación | `kds.*` | Entrega **y operativa** (la estación recibe el ticket, §5.1) |
| `ticket.item_changed` | Modificación o cancelación de un ítem enviado | Estación afectada, mesero | `kds.*`, `waiter.*` | Entrega **y operativa** (la estación confirma el cambio) |
| `ticket.item_status_changed` | Ítem recibido, preparando o listo | Mesero responsable, gerente, caja | `orders`, `waiter.*` | No |
| `item.ready` | Un ítem queda listo | Mesero responsable | `waiter.*` | No (con aviso sonoro) |
| `ticket.ready` | Todos los ítems de un ticket listos | Mesero responsable | `waiter.*` | No |
| `ticket.late` | El ticket supera el tiempo objetivo | Estación, gerente | `kds.*`, `approvals` | No |
| `bill.requested` | El mesero pide la cuenta | Caja | `cash` | No |
| `payment.registered` | Se registra un pago | Caja, mesero (cuenta), gerente | `cash`, `orders` | No |
| `order.closed` | Pedido pagado y servido | Mesero, caja, gerente | `orders` | No |
| `approval.requested` / `approval.decided` | Solicitud y decisión de autorización | Supervisores / solicitante | `approvals`, `waiter.*` | Entrega |
| `cash.session_opened` / `cash.session_closed` | Apertura o cierre de caja | Gerente, caja | `cash` | No |
| `cash.difference_detected` | Diferencia en un cierre | Gerente, administrador | `approvals` | No |
| `product.availability_changed` | Producto agotado o repuesto | Meseros, caja, QR | `catalog` | No |
| `stock.low` | Stock cruza el mínimo | Encargado de inventario, gerente | `inventory` | No |
| `purchase.received` | Recepción de compra | Encargado de inventario, compras | `inventory` | No |
| `reservation.created` / `reservation.arriving` | Nueva reserva o próxima llegada | Recepción, gerente | `floor` | No |
| `subscription.status_changed` | Cambia el estado de la suscripción | Administradores; todos los usuarios (para el aviso y el bloqueo) | `tenant` | Entrega |
| `session.permissions_changed` | Cambian rol o sucursales | La membresía afectada | `waiter.*` | Entrega (el cliente se reconfigura) |
| `qr.order_status_changed` | Avance del pedido del cliente | Cliente QR | `qr.*` | No |

Los eventos con confirmación de **entrega** se reenvían hasta recibir `ack` técnico del cliente (reintentos con *backoff* hasta un límite) y, si no llega, se recuperan al volver mediante el cursor (§6). La confirmación **operativa** es una acción de negocio distinta (§5.1).

## 5. Formato del mensaje

```json
{
  "event_id": "018f...uuid",
  "type": "ticket.item_changed",
  "tenant_id": "…",
  "stream": "b:3f2a…:kds:parrilla",
  "seq": 120394,
  "entity": { "type": "kitchen_ticket_item", "id": "…", "version": 7 },
  "occurred_at": "2026-11-21T14:03:11.231Z",
  "actor": { "membership_id": "…", "name": "Carlos M." },
  "data": { "...": "campos mínimos para actualizar la vista" },
  "delivery_ack": true
}
```

- `data` es **mínimo**: lo suficiente para actualizar la pantalla; si falta algo, el cliente consulta la API.
- No incluye datos personales ni importes a destinatarios que no los necesitan (cocina nunca recibe importes).
- `stream` + `seq` forman el **cursor**; son contiguos **dentro del flujo** sucursal + canal (§2.2).
- `delivery_ack` solo indica que el servidor espera un `ack` técnico.
- Mensajes del cliente al servidor: `subscribe`, `unsubscribe`, `ack`, `resume`, `ping`. Cualquier otro tipo se rechaza.

### 5.1 Niveles de confirmación (conceptos distintos)

| Nivel | Qué confirma | Quién lo emite | Cómo | ¿Cambia estado de negocio? |
|---|---|---|---|---|
| **1. Entrega técnica** (`ack`) | Que la conexión recibió el mensaje | El cliente, automáticamente | Mensaje `ack{event_id}` por el WebSocket; efímero (Redis y métricas) | **No.** Solo detiene reintentos de entrega y sirve para diagnóstico |
| **2. Recepción operativa del ticket** | Que una persona o la estación **aceptó** el ticket y asume la preparación | Cocina | `POST /kds/tickets/{id}/receive` (idempotente) → `kitchen_ticket_items.status = received`, `received_by`, `received_at` | **Sí.** El mesero ve "cocina recibió". Si pasa el tiempo configurado sin recepción, se emite `ticket.unreceived` |
| **3. Confirmación de preparación** | Que el producto se está preparando o está listo | Cocina | `POST …/start` → `preparing`; `POST …/ready` → `ready` | **Sí.** Genera `item.ready` para el mesero |
| **4. Confirmación de cambio o cancelación** | Que la estación **leyó** una modificación o cancelación | Cocina | `POST …/changes/{id}/ack` → `kitchen_ticket_changes.acked_at`, con `already_started` si la preparación ya había comenzado | **Sí.** Puede reclasificar la anulación (RN-ORD-7) |

Reglas:

1. Un `ack` técnico **nunca** se interpreta como "cocina recibió". Que un ticket se haya mostrado en pantalla tampoco: se requiere la acción de recepción.
2. Una estación puede configurarse con `auto_receive`; en ese caso el sistema registra `received_by = sistema` y la interfaz lo distingue. Es un ajuste explícito por estación, no un valor por defecto.
3. Los estados de preparación viven solo en `kitchen_ticket_items` (P-23); `order_items` no los copia.
4. Sin conexión de la pantalla, el ticket sigue en `pending`; la alerta `ticket.unreceived` avisa al gerente.

## 6. Reconexión y reanudación

**La reanudación se sirve desde PostgreSQL, no desde Redis.** Redis solo difunde en vivo; si se cae, se reinicia o pierde mensajes, ningún evento confirmado se pierde porque está en `outbox_events`.

```mermaid
sequenceDiagram
  participant C as Cliente
  participant S as Servidor
  participant DB as PostgreSQL
  C-xS: Conexión caída
  C->>C: Mostrar "sin conexión", seguir con datos en caché
  loop backoff exponencial con jitter
    C->>S: Reconectar (cookie de sesión)
  end
  S-->>C: Conectado (permisos vigentes)
  C->>S: resume { cursores por flujo }
  S->>DB: Leer eventos con seq mayor al cursor, en orden, por flujo
  DB-->>S: Eventos contiguos
  S-->>C: Reenvío filtrado por permisos vigentes
  S-->>C: caught_up { seq por flujo }
  C->>C: Aplicar por versión, deduplicar por event_id, retomar el modo en vivo
```

| Aspecto | Regla |
|---|---|
| Cursor | Un mapa por flujo suscrito: `{"b:<branch>:kds:<station>": 1204, "w:<membership>": 77}`; el cliente lo guarda al aplicar cada evento. Los flujos que no solicitó no forman parte del cursor |
| Empalme con el modo en vivo | Mientras reproduce, el cliente **encola** los eventos en vivo que llegan y los aplica al terminar; la contigüidad de `seq` permite detectar el empalme exacto |
| Detección de pérdida | Dentro de un flujo, un `seq` distinto de `último + 1` es un hueco real; el `stream_head` periódico delata pérdidas al final del flujo (§2.2) |
| Redis caído o reiniciado | La difusión se interrumpe; los clientes notan el hueco o el silencio (el latido) y reanudan desde la base. Al volver Redis, el despachador publica lo pendiente |
| Retención | 72 h; un cursor anterior recibe `needs_resync` y el cliente reconsulta los *snapshots* por API |
| Permisos | La reproducción filtra con los permisos **vigentes**; un cambio de rol durante la desconexión se respeta |
| Latido | `ping`/`pong` cada 20–30 s; sin respuesta → reconexión |
| Reconexión | 0,5 s → 1 s → 2 s … máximo 30 s, con *jitter* |
| Indicador | "En línea", "Reconectando" o "Sin conexión" (banner de #34); en KDS se destaca con claridad |
| Respaldo | Si el socket no se restablece, el cliente consulta la API cada 10–15 s los datos críticos de su rol |

Un cliente nuevo (sin cursor) carga primero el *snapshot* por API, que incluye el `seq` vigente de cada flujo, y desde ahí sigue en vivo.

## 7. Duplicados, orden y concurrencia

| Problema | Tratamiento |
|---|---|
| Mensaje duplicado | El cliente guarda los últimos N `event_id` y descarta repetidos |
| Mensaje fuera de orden | Dentro de un flujo no ocurre (contiguo y ordenado por `seq`); entre flujos y entidades el cliente aplica solo si `version > local`. Un salto de versión se resuelve consultando la entidad por API |
| Actualizaciones simultáneas | Las mutaciones usan `If-Match`; el evento posterior siempre trae el estado final |
| Doble notificación crítica | `event_id` + `ack`; el servidor no reenvía lo ya confirmado |
| Eventos de transacciones revertidas | No existen (outbox y contador revierten con la transacción) |
| Eventos de dos transacciones que confirman en otro orden | Imposible dentro de un flujo: el contador serializa la asignación de `seq` hasta el `COMMIT` (§2.1) |
| Tormenta de eventos | El cliente agrupa actualizaciones por entidad en una ventana de 100–200 ms antes de renderizar |
| Evento sin permiso | El consumidor lo descarta; no se filtra en el cliente |
| Doble envío de comanda | Idempotencia en la API (ARQUITECTURA §7.1); no depende del socket |

## 8. Seguridad del canal

| Control | Detalle |
|---|---|
| Handshake | Validación de `Origin`, sesión válida, usuario activo, suscripción no bloqueante para la lectura |
| Tenant | Resuelto del servidor; el cliente no lo envía |
| Suscripciones | Cada `subscribe` se autoriza por sucursal y permiso |
| Cambio de permisos | `session.permissions_changed` → el consumidor recalcula grupos y cierra los no autorizados en < 5 s |
| Revocación de sesión | Cierre con código `4401` |
| Límites | Máximo de mensajes por segundo y tamaño por mensaje; desconexión ante abuso |
| Tamaño de grupo | Un solo grupo por canal y sucursal; no hay difusión a todo el tenant salvo `tenant` |

## 9. Notificaciones

| Tipo | Canal en v1 | Notas |
|---|---|---|
| Interna (centro de notificaciones #37) | Sí | Persistida en `notifications` con lectura |
| Alerta sonora | Sí (cliente) | KDS, mesero (ítem listo), caja (cuenta pedida); configurable por usuario (#24) |
| Push web (PWA) | Propuesto (O-08) | Solo para "pedido listo" y "autorización pendiente" |
| Correo | Por decidir (O-08) | Avisos de vencimiento a propietarios |
| SMS / WhatsApp | **Futuro** | No se muestra como disponible |

Reglas: las notificaciones se emiten por **rol, sucursal y configuración** del tenant (`notification_rules`); un mismo evento no genera notificaciones duplicadas (clave `kind + entity_id + user`).

## 10. Criterios de aceptación

| ID | Criterio |
|---|---|
| AC-RT-01 | **Dado** un mesero que envía una ronda, **cuando** se confirma la transacción, **entonces** cada estación recibe su ticket en menos de 1 s en condiciones normales, sin recargar la página. |
| AC-RT-02 | **Dado** un evento que llega dos veces, **cuando** el cliente lo recibe, **entonces** la interfaz cambia una sola vez. |
| AC-RT-03 | **Dado** dos eventos de la misma entidad que llegan en orden inverso, **cuando** se aplican, **entonces** el estado final corresponde a la versión mayor. |
| AC-RT-04 | **Dado** una pantalla de cocina desconectada 5 minutos, **cuando** reconecta, **entonces** recibe los tickets perdidos por cursor y no duplica los vistos. |
| AC-RT-05 | **Dado** un usuario sin permiso `cash.view`, **cuando** intenta suscribirse al canal `cash`, **entonces** es rechazado y no recibe ningún evento. |
| AC-RT-06 | **Dado** un cambio de rol de un mesero a cocina, **cuando** se guarda, **entonces** en menos de 5 s su conexión deja de recibir eventos de mesero y recibe los de su nuevo rol. |
| AC-RT-07 | **Dado** una transacción revertida, **cuando** se revisa el flujo de eventos, **entonces** no se emitió ninguno. |
| AC-RT-08 | **Dado** un tenant A y un tenant B conectados, **cuando** A genera 1.000 eventos, **entonces** B no recibe ninguno (ISO-08). |
| AC-RT-09 | **Dado** una cancelación de ítem enviada a cocina, **cuando** la pantalla de estación está desconectada, **entonces** al reconectar muestra la alerta y exige confirmación. |
| AC-RT-10 | **Dado** que Redis no está disponible, **cuando** el usuario sigue operando, **entonces** las escrituras funcionan, los eventos quedan en el outbox y se publican al recuperarse. |
| AC-RT-11 | **Dado** dos transacciones del mismo flujo que se inician en orden A, B y confirman B, A, **cuando** un consumidor lee con un cursor, **entonces** nunca omite un evento y los `seq` son contiguos (prueba de concurrencia sobre el contador). |
| AC-RT-12 | **Dado** un cliente con cursor `N`, **cuando** Redis está caído durante la reanudación, **entonces** recibe los eventos `N+1…M` desde PostgreSQL. |
| AC-RT-13 | **Dado** un `ack` técnico de un ticket sin acción de recepción, **cuando** pasa el tiempo configurado, **entonces** el ticket sigue `pending` y se emite `ticket.unreceived`. |
| AC-RT-14 | **Dado** un cliente que recibe `seq` 10 y luego 12, **cuando** detecta el hueco, **entonces** pide reanudación y recibe el 11 antes de aplicar el 12. |
| AC-RT-15 | **Dado** dos tenants con eventos simultáneos, **cuando** se inspeccionan los contadores y los grupos, **entonces** ningún `seq` ni grupo se comparte entre ellos. |

## 11. Capacidad y límites (objetivo v1)

| Dimensión | Objetivo |
|---|---|
| Conexiones simultáneas | 500 (ARQUITECTURA §14) |
| Eventos por sucursal en hora pico | Decenas por minuto; diseño probado hasta ~10× |
| Latencia de entrega p95 (misma región) | < 1 s |
| Tamaño máximo de mensaje | 8 KB |
| Escalado | Más instancias ASGI detrás de un balanceador con afinidad no requerida (el estado vive en Redis y PostgreSQL) |

## 12. Fallos y degradación

| Fallo | Efecto | Respuesta |
|---|---|---|
| Cae un proceso ASGI | Clientes reconectan a otro | Reanudación por cursor |
| Cae Redis | Sin difusión en vivo; la API sigue | Los eventos quedan en `outbox_events`; los clientes reanudan **desde PostgreSQL** (§6) y el barrido publica al volver |
| Cae PostgreSQL | No hay operación | Mantenimiento; los clientes muestran estado |
| Red del restaurante inestable | Reconexiones frecuentes | Cola local de comandas (F13), indicador visible |
| Cliente con reloj incorrecto | Ninguno: se usa la hora del servidor | — |
