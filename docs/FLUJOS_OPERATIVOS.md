# Flujos operativos

Cada flujo indica actores, precondiciones, pasos, eventos, excepciones y pantallas de referencia (numeración de INVENTARIO_PANTALLAS). Las reglas citadas están en REGLAS_NEGOCIO; las entidades, en MODELO_DATOS §13; los eventos de tiempo real, en TIEMPO_REAL §4.

## Índice

| ID | Flujo | Fase | Pantallas |
|---|---|---|---|
| F1 | Alta de un restaurante (tenant) | 1 | #3, #12 |
| F2 | Cobranza manual, vencimiento y reactivación | 1 | #5, #6–#11 |
| F3 | Configuración inicial del restaurante | 2 | #13, #14, #15, #17, #18 |
| F4 | Abrir mesa y tomar comanda | 3 | #19–#23 |
| F5 | Cocina: preparación por estación | 3 | #25, #26 |
| F6 | Cobro, división de cuenta y comprobante | 4 | #27–#30 |
| F7 | Anulación y autorización de supervisor | 4 | #33 |
| F8 | Apertura y cierre de caja | 4 | #31, #32 |
| F9 | Inventario, compras y recepción | 5 | #39–#42 |
| F10 | Reservas y lista de espera | 6 | #45 |
| F11 | Pedido por menú QR | 6 | #48–#50 |
| F12 | Delivery y para llevar | 6 | #47 |
| F13 | Conexión inestable (PWA) | 3 | #34 |

---

## F1. Alta de un restaurante

**Actores**: superadmin, propietario.
**Precondición**: plan y módulos definidos en el catálogo.
**Principio (P-21).** Una transacción de base de datos vive en **una sola conexión**. El alta ocurre por completo en el alias `platform` (tablas de plataforma + una función `SECURITY DEFINER` que siembra las tablas del tenant), de modo que es **una única transacción atómica**. Ninguna operación abarca los alias `default` y `platform`. Los efectos externos (correo, almacenamiento) se hacen **después** del `COMMIT`, con trabajos reanudables.

```mermaid
sequenceDiagram
  participant SA as Superadmin
  participant P as API de plataforma
  participant DB as PostgreSQL (alias platform)
  participant W as Celery
  participant M as Correo
  participant O as Propietario
  SA->>P: Datos del negocio, plan, módulos, límites, administrador + Idempotency-Key
  P->>DB: BEGIN
  P->>DB: provisioning_jobs (clave única) y validar slug
  P->>DB: tenants, subscriptions, tenant_modules, límites, auth_tokens (invitación)
  P->>DB: SELECT provisioning.seed_tenant(tenant_id, seed_version)
  Note over DB: La función fija app.tenant_id y siembra: roles base,<br/>ajustes, métodos de pago, membresía del administrador
  P->>DB: platform_audit_log, job = db_committed
  P->>DB: COMMIT
  P-->>SA: 201 con tenant y estado del job
  P->>W: finish_provisioning(job_id)
  W->>M: Enviar invitación (idempotente por auth_token)
  W->>DB: job = completed
  M-->>O: Correo con enlace de un solo uso
  O->>P: Define contraseña y activa 2FA (crea o vincula identidad)
```

| Paso | Detalle |
|---|---|
| 1. Solicitud | 4 pasos de la pantalla #3. El `Idempotency-Key` identifica la intención; `provisioning_jobs` guarda `payload_hash` |
| 2. Transacción única | Valida, crea el tenant en estado `provisioning`, suscripción, módulos y límites, la invitación y siembra el tenant con `provisioning.seed_tenant`, que es **idempotente** (`tenant_seed_log`, `ON CONFLICT DO NOTHING`). El tenant pasa a `active` en esa misma transacción |
| 3. Post-commit | Envío de la invitación, preparación del prefijo de almacenamiento, notificación al superadmin. Cada paso registra su resultado en `provisioning_jobs` |
| 4. Aceptación | El propietario abre el enlace; si el correo ya tiene identidad, se **vincula** sin revelar al tenant si ya existía (MODELO_MULTI_TENANT §9.1); si no, se crea |

**Recuperación ante errores**

| Falla en… | Estado resultante | Recuperación |
|---|---|---|
| Validación o error de base de datos antes del `COMMIT` | Nada persiste (rollback total) | Reintentar con la misma clave: una nueva ejecución limpia |
| Respuesta HTTP perdida tras el `COMMIT` | Tenant creado, job `db_committed` | Reintentar con la misma clave: devuelve el job y el tenant existentes |
| `seed_tenant` falla a mitad | Rollback completo; el tenant nunca existió | Reintentar; la función es idempotente |
| Proceso cae tras el `COMMIT`, antes de encolar | Job en `db_committed` | Un barrido periódico retoma los jobs en `db_committed` con más de 5 minutos |
| Proveedor de correo caído | Job `db_committed`, invitación pendiente | Reintentos con retroceso; el superadmin puede reenviar; el tenant ya existe |
| Reintentos agotados | Job `failed` + alerta | El superadmin reintenta o marca el tenant como `closed` (nunca se borra) |
| Colisión de `slug` | `409` antes de insertar | Elegir otro identificador |

**Excepciones**: límite de plan inconsistente → rechaza; correo del administrador ya usado en otro tenant → permitido (una persona puede trabajar en varios), sin revelar nada entre tenants.
**Auditoría**: `platform_audit_log` (quién, plan, módulos, job). **Criterios**: AC-F1 — tras crear el tenant, el administrador puede aceptar la invitación e iniciar sesión, y ninguna consulta suya devuelve datos de otro tenant (ISO-06); AC-F1b — repetir la solicitud con la misma clave **no** duplica tenant, suscripción ni invitación; AC-F1c — si el proceso muere justo después del `COMMIT`, el barrido completa el job y la invitación se envía una sola vez.

---

## F2. Cobranza manual, vencimiento y reactivación

```mermaid
flowchart TD
  A[Periodo vigente] -->|avisos: 15, 7, 3, 1 días| B[Aviso en el sistema]
  B --> C{¿Vence sin pago?}
  C -- No: pago verificado --> A
  C -- Sí --> D[Gracia: 7 días por defecto, operación completa]
  D --> E{¿Reporta pago?}
  E -- Sí --> F[Superadmin verifica]
  F -- Verificado --> A
  F -- Rechazado --> D
  E -- No, termina la gracia --> G[Modo restringido]
  G --> H[Solo lectura, exportar, cerrar caja, resolver órdenes abiertas]
  H --> I{¿Pago?}
  I -- Sí, verificado --> A
  I -- Decisión del superadmin --> J[Suspendido]
  J -- Pago verificado --> A
```

| Paso | Detalle |
|---|---|
| Avisos | Tarea programada; notificación interna a PRO, ADM y GER con enlace a "Mi suscripción" (#11) |
| Reporte de pago | Desde el portal restringido (#6, #7, #8) o desde #11: monto, fecha, referencia, comprobante |
| Verificación | Superadmin en #5 contrasta con el extracto y registra el pago con periodo cubierto |
| Reactivación | Inmediata al verificar; las sesiones abiertas reciben `subscription.status_changed` y se desbloquean sin reiniciar (#9, #10) |
| Extensión de gracia | Solicitud del tenant y aprobación del superadmin |

**Excepciones**: referencia duplicada → advertencia al superadmin; pago por monto menor → registro parcial, la suscripción no se reactiva hasta completar; pago anulado → se recalcula el estado; moneda distinta → se guarda el tipo de cambio usado.
**Criterios**: AC-SUB-01 a AC-SUB-08.

---

## F3. Configuración inicial del restaurante

Pasos del asistente (#13): negocio → sucursal → salón y mesas → caja y comprobantes → cocina → inventario → equipo → módulos.

| Paso | Resultado | Dependencia |
|---|---|---|
| Negocio | Moneda, zona horaria, idioma, datos de contacto | tenant |
| Sucursal | Nombre, horarios, prefijo de pedidos | branch |
| Salón y mesas | Áreas y mesas (editor #18) | floor |
| Caja y comprobantes | Métodos de pago, propina, tope de descuento sin PIN, serie de comprobante interno, fondo de caja | pos |
| Cocina | Estaciones, tiempos objetivo, impresoras | kds |
| Inventario | Almacenes, unidades, ingredientes (opcional) | inventory |
| Equipo | Usuarios, roles, PIN, terminales | core |
| Módulos | Activar o desactivar los incluidos en el plan | plan |

Reglas: cada paso se guarda por separado y puede **omitirse**; el restaurante puede operar con la configuración mínima (sucursal, una mesa, un producto, un método de pago). El asistente muestra el avance y no bloquea la operación.
**Criterio**: AC-F3 — un tenant nuevo puede completar una venta de prueba tras el paso "Caja y comprobantes".

---

## F4. Abrir mesa y tomar comanda

```mermaid
sequenceDiagram
  participant W as Mesero (PWA)
  participant API as API
  participant DB as PostgreSQL
  participant RT as Tiempo real
  participant K as KDS
  W->>API: POST /table-sessions (mesa, comensales) + Idempotency-Key
  API->>DB: INSERT table_sessions (único por mesa abierta)
  DB-->>API: ok o conflicto
  API-->>W: sesión o 409 table_already_open
  W->>API: POST /orders/{id}/items (producto, variante, modificadores)
  API->>DB: Valida disponibilidad y precio vigente, crea ítem
  W->>API: POST /orders/{id}/rounds/send + Idempotency-Key
  API->>DB: Transacción: ronda, tickets por estación, consumo de stock, outbox
  API-->>W: Ronda enviada
  DB-->>RT: Outbox → eventos
  RT-->>K: ticket.created (por estación)
  RT-->>W: order.updated (confirmación a otros dispositivos)
```

| Paso | Regla |
|---|---|
| Ver mesas | Mapa con estado derivado; en tiempo real (RN-MES) |
| Abrir | RN-MES-1/2/3 |
| Agregar productos | Variantes y modificadores obligatorios validados (RN-CAT-5); productos agotados rechazados (RN-CAT-2) |
| Enviar | Crea ronda y tickets; descuenta stock (RN-INV-2); `Idempotency-Key` |
| Pedir cuenta | Marca `bill_requested_at` en la sesión (estado visible `bill_requested`) y notifica a caja (RN-MES-6) |
| Transferir mesa | RN-MES-5 |

**Excepciones**: conexión perdida al enviar (F13), producto agotado (RN-CAT-4), sesión modificada por otro (409 `If-Match`), usuario sin la sucursal (403).
**Criterios**: AC-ORD-01, 02, 05, 07.

---

## F5. Cocina

La preparación tiene **una sola fuente de verdad**: `kitchen_ticket_items.status` (P-23). El estado del ticket se deriva; el pedido no copia la preparación.

```mermaid
stateDiagram-v2
  [*] --> pending: ticket creado al enviar la ronda
  pending --> received: la estación recibe (acción operativa)
  received --> preparing: inicia preparación
  preparing --> ready: listo
  pending --> cancelled: cancelación autorizada
  received --> cancelled: cancelación autorizada
  preparing --> cancelled: cancelación autorizada (merma)
  ready --> [*]: el mesero sirve (order_items.service_status)
```

| Paso | Detalle |
|---|---|
| Llegada | El ticket aparece con sonido, sin recargar. El `ack` técnico del mensaje no cuenta como recepción |
| Recepción operativa | La estación pulsa recibir (o tiene `auto_receive` explícito): `received`, con quién y cuándo. Si no ocurre en el tiempo configurado → alerta `ticket.unreceived` |
| Preparación | Por ítem: `preparing` → `ready`. Las bebidas pueden estar listas antes que el plato fuerte |
| Aviso al mesero | `item.ready` por ítem y `ticket.ready` cuando todo el ticket está listo |
| Atraso | Sobre `target_minutes` el ticket cambia de color y se notifica al gerente |
| Modificación o cancelación | Alerta destacada; la estación la confirma y declara si ya había empezado (`kitchen_ticket_changes.acked_at`, `already_started`) |
| Archivo | Cuando todos sus ítems están servidos o anulados, cocina puede archivar el ticket (`archived_at`) |

**Excepciones**: pantalla desconectada (la comanda sigue en el servidor; al volver reanuda por cursor y, mientras tanto, el ticket sigue `pending` y se alerta), estación sin pantalla (impresión por ruta, fase 3 mínima con el navegador), doble clic de dos pantallas (RN-KDS-2).

---

## F6. Cobro, división de cuenta y comprobante

```mermaid
sequenceDiagram
  participant C as Cajero
  participant API as API
  participant DB as PostgreSQL
  participant RT as Tiempo real
  C->>API: GET cuenta (pedido, saldo)
  C->>API: POST descuento (opcional)
  alt sobre el tope
    API-->>C: Requiere aprobación
    C->>API: Solicita, el supervisor autoriza con PIN (F7)
  end
  C->>API: POST /payments (método, monto, propina, entregado, referencia) + Idempotency-Key
  API->>DB: Bloquear pedido y sesión de caja, validar saldo, insertar pago y asignaciones
  DB-->>API: pago confirmado
  API->>DB: Actualizar payment_status y paid_total, outbox
  API-->>C: Pago registrado y saldo
  opt saldo cero
    API->>DB: Emitir comprobante interno (serie y número)
    API->>DB: Evaluar cierre operativo (RN-ORD-16)
  end
  DB-->>RT: payment.registered, order.updated, table.updated
```

**Qué ocurre cuando el saldo llega a cero** (RN-ORD-16): se marca la **cuenta pagada** y se emite el comprobante. El pedido y la mesa **no se cierran por pagar**:

| Situación al llegar a saldo cero | Pedido | Mesa |
|---|---|---|
| Todos los ítems servidos | `closed` de inmediato | Sesión cerrada → `needs_cleaning` |
| Quedan ítems por preparar o servir | Sigue `open` | `occupied`, marca "cobrada · entrega pendiente" |
| Al servir el último ítem | `closed` | Sesión cerrada → `needs_cleaning` |

| Paso | Detalle |
|---|---|
| Revisar cuenta | Ítems, descuentos, propina sugerida, saldo |
| Dividir | Por productos, cantidades, personas o porcentajes; reparto en centavos enteros y asignaciones que suman el pago (RN-PAG-5, RN-PAG-18) |
| Pagos parciales y combinados | Varios `payments` hasta saldo 0 |
| Efectivo | `amount`, `tip_amount`, `tendered`, `change_given` (RN-PAG-2) |
| Comprobante | Interno, con serie y número; uno por pedido o uno por pagador en cuentas divididas (`receipt_payments`); con o sin NIT/CI |
| Registro manual | Tarjeta, QR y transferencia llevan referencia; **no se verifican** con el banco |

**Excepciones**: sobrepago (rechazado), cobro doble (E-10), caída de red tras el envío (E-11), caja en `closing` (`409 session_closing`), suscripción restringida (permitido para órdenes abiertas, RN-SUB-6).
**Criterios**: AC-CAJ-01, 02, 03, 08; AC-ORD-08.

---

## F7. Anulación y autorización de supervisor

```mermaid
sequenceDiagram
  participant S as Solicitante (mesero o cajero)
  participant API as API
  participant G as Supervisor
  participant DB as PostgreSQL
  S->>API: Solicita anulación (ítem, motivo)
  API->>DB: Crea approval pending (expira)
  API-->>G: Notificación y cola de autorizaciones (#33)
  G->>API: Aprueba con PIN o rechaza
  API->>API: Verificar permiso authorize y que decididor ≠ solicitante
  alt aprobado
    API->>DB: Transacción: item_void, ajuste de stock (revierte o merma), evento a cocina, audit_log
    API-->>S: Anulado
  else rechazado o expira
    API-->>S: No autorizado
  end
```

Casos: anular ítem (etapas de RN-ORD-7), cancelar pedido, descuento sobre tope, cortesía, reembolso, anulación de pago o comprobante, reabrir cuenta, ajuste de stock sobre umbral, cierre de caja con diferencia (`approvals.kind`).
**Reglas**: el PIN lo valida el servidor; los fallos siguen la política única de SEGURIDAD §2.3 (3 fallos bloquean al **usuario en esa terminal** 5 minutos; 10 por hora lo bloquean en todas; 20 en 10 minutos bloquean la terminal); la aprobación expira (sugerido 10 minutos, configurable); SoD-1. **Un solo supervisor disponible**: si es quien solicita, no puede aprobarse a sí mismo (SoD-1) salvo que el tenant active `self_authorization_limit` (O-19, desactivado por defecto) para importes bajos; en ese caso queda registro de severidad alta y aviso al propietario. Alternativa: la **aprobación remota** de otra persona con el permiso, desde otra sesión, con su propio PIN. El autorizador debe tener el permiso **en la sucursal del pedido** (RB-7).
**Criterios**: AC-RBAC-02, 03; AC-ORD-03, 04.

---

## F8. Apertura y cierre de caja

```mermaid
flowchart TD
  A[Cajero elige caja] --> B{¿Caja libre y sesión previa cerrada?}
  B -- No --> X[Rechazo con motivo]
  B -- Sí --> C[Cuenta el efectivo inicial por denominación]
  C --> D{¿Diferencia con el fondo sugerido sobre umbral?}
  D -- Sí --> E[Autoriza supervisor con PIN]
  D -- No --> F[Sesión abierta]
  E --> F
  F --> G[Cobros, ingresos, retiros, gastos, reembolsos]
  G --> H[Iniciar cierre: estado closing]
  H --> I[Declarar efectivo contado]
  I --> J{¿Pendientes de aprobación o pagos sin confirmar?}
  J -- Sí --> X2[No se puede cerrar]
  J -- No --> K{¿Diferencia sobre tolerancia?}
  K -- Sí --> L[Autoriza supervisor]
  K -- No --> M[Cerrada: reporte Z]
  L --> M
```

| Concepto | Detalle |
|---|---|
| Efectivo esperado | `fondo + cobros_efectivo + propinas_efectivo + ingresos − retiros − gastos − entregas_propina − reembolsos_efectivo ± ajustes` (RN-CAJ-4); pagos no efectivo y reembolsos por otros medios no cuentan |
| Varios cajeros | Cada caja física tiene su sesión; los pagos van a la caja donde se registran |
| Turnos | `shift_label` y `business_date`; el día operativo puede cruzar medianoche |
| Cuentas abiertas al cerrar | Pasan al turno siguiente (RN-CAJ-7) |
| Reporte | X parcial y Z definitivo, ambos **internos**; el Z no se transmite a ninguna autoridad |

**Criterios**: AC-CAJ-04, 05, 06, 07.

---

## F9. Inventario, compras y recepción

```mermaid
flowchart LR
  OC[Orden de compra] -->|enviada| PR[Recepción]
  PR -->|cantidad recibida| SM1[stock_movement purchase_in]
  VENTA[Ítem enviado a cocina] -->|receta vigente| SM2[stock_movement sale_out]
  ANUL[Anulación antes de preparar] --> SM3[return_in]
  PREP[Anulación tras preparar] --> W[waste_record]
  CONT[Conteo físico] --> AJ[stock_adjustment] --> SM4[adjustment]
  TR[Transferencia] --> SM5[transfer_out / transfer_in]
  SM1 & SM2 & SM3 & SM4 & SM5 & W --> BAL[stock_balances]
  BAL -->|cruza mínimo| ALT[Alerta stock.low]
```

| Paso | Detalle |
|---|---|
| Compra | OC por proveedor y almacén; estados `draft → sent → partially_received → received` |
| Recepción | Se registra lo recibido, lo rechazado y el documento del proveedor; entra al stock solo lo aceptado (RN-COM-2/3) |
| Consumo | Al enviar el ítem a cocina; si `inventory` no está activo, se ignora (RN-MOD-4) |
| Diferencias | Conteo físico → ajuste con motivo y, sobre el umbral, autorización |
| Costos | Costo promedio ponderado por ingrediente (RN-INV-16); el escandallo calcula el costo del plato |
| Pago al proveedor | Registro separado de los cobros a clientes |

**Excepciones**: receta sin conversión de unidad (no se guarda), stock negativo (alerta), recepción mayor a la pedida (confirmación).

---

## F10. Reservas y lista de espera

1. El personal (o, más adelante, el cliente por web) elige fecha, hora y personas; el sistema propone mesas disponibles según capacidad y duración.
2. Al confirmar, la restricción de exclusión impide el solape (RN-RES-1). Dos solicitudes simultáneas: una gana, la otra recibe `409 slot_taken`.
3. Llegada: el recepcionista registra la llegada y **sienta** al cliente: se crea la sesión de mesa (F4) y la reserva pasa a `seated`.
4. Tarde, cancelación, reprogramación y extensión siguen RN-RES-4 a RN-RES-7.
5. Lista de espera: el recepcionista agrega clientes sin reserva; al liberarse una mesa se ofrece a la fila.

Notificación al cliente: interna al personal en v1; mensajería externa es futura (O-08).

---

## F11. Pedido por menú QR

```mermaid
sequenceDiagram
  participant Cl as Cliente (móvil)
  participant API as API pública
  participant DB as PostgreSQL
  participant R as Restaurante (tiempo real)
  Cl->>API: GET /qr/{token} (token firmado de la mesa)
  API->>API: Verificar firma, vigencia y tenant
  API-->>Cl: Menú con disponibilidad y precios del canal QR
  Cl->>API: POST /qr/orders (ítems) + Idempotency-Key
  API->>DB: Crear pedido qr (pendiente de confirmación o confirmado)
  DB-->>R: order.created
  R->>R: El mesero confirma (si la sucursal lo exige)
  R-->>Cl: Estado del pedido
```

Reglas: el QR identifica mesa y sucursal pero **no concede identidad**: el token se rota al cerrar la sesión de la mesa; el pedido sigue el flujo F4/F5; el cliente no cancela ítems enviados; límites de frecuencia por token.
El administrador define si el QR solo muestra el menú o también permite pedir (módulo `qr_menu`).

---

## F12. Delivery y para llevar

1. Se registra cliente, teléfono, dirección y referencias; se elige la zona; el sistema calcula el costo de envío.
2. Se toman los productos (como en F4, sin sesión de mesa) y se envían a cocina.
3. Se asigna repartidor propio. Estados: recibido → confirmado → en preparación → listo → en camino → entregado (o cancelado).
4. Para llevar: hora estimada de recojo y estado de entrega.
5. Cobro: contra entrega o al recoger, con F6.

Plataformas externas: **no hay integración**; solo pedidos propios (RN-DEL-6).

---

## F13. Conexión inestable (PWA)

Reglas completas en REGLAS_NEGOCIO §5.3 (RN-OFF-1…10). Alcance a aprobar: O-12, O-21.

```mermaid
flowchart TD
  A[Acción del usuario] --> B{¿Es una operación encolable?}
  B -- No: cobro, anulación, caja, stock, abrir mesa --> E[Requiere servidor: bloquear con mensaje claro]
  B -- Sí: comanda o servir ítem --> C{¿Hay conexión?}
  C -- Sí --> D[Enviar con Idempotency-Key]
  C -- No --> F[Guardar en cola: En cola]
  D --> H{¿Respuesta del servidor?}
  H -- No llegó --> F
  H -- Sí --> R[Mostrar resultado por línea]
  F --> I[Reconexión]
  I --> J{¿Antigüedad menor a 12 h?}
  J -- No --> X[Caducada: rehacer como acción nueva]
  J -- Sí --> K[Reenviar con la misma clave y su tiempo de espera]
  K --> R
  R --> S[Aceptada / A revisar / Rechazada]
```

### Estados visibles al usuario

| Estado | Significado | Color y texto |
|---|---|---|
| En cola | Guardada en el dispositivo, **no** vista por cocina | Gris, "En cola · sin enviar" |
| Enviando | Petición en curso | Neutro, indicador de progreso |
| Aceptada por el servidor | Respuesta 2xx con resultado por línea | Verde, "Aceptada" (solo aquí aparece "enviada a cocina") |
| A revisar | Conflicto que requiere decisión | Ámbar |
| Rechazada | El servidor no la aceptó | Rojo, con motivo |
| Caducada | Superó la caducidad | Rojo, "Rehacer" |

### Qué pasa en cada escenario

| Escenario | Comportamiento |
|---|---|
| Empleado desconectado | Puede armar y "enviar" comandas a la cola y servir ítems; no puede cobrar, anular, abrir mesa, abrir caja ni ajustar stock |
| Comanda en cola | Muestra "En cola"; la cocina no la ve; la clave de idempotencia y `queued_at` se guardan con la acción |
| Cambia un precio | Se cobra el menor entre el precio mostrado (verificado contra el catálogo descargado) y el vigente; si no se puede verificar, la línea queda en revisión y no se cobra hasta resolver (RN-OFF-4, RN-OFF-11) |
| Se agota un producto | Esa línea se rechaza, el resto se acepta; el mesero decide qué hacer (RN-OFF-5) |
| La mesa fue modificada por otro | Cerrada → comanda rechazada y devuelta como borrador; transferida → según modalidad compartida o asignada; agregar ronda no choca con la versión del pedido (RN-OFF-6) |
| Se procesa tras reconectar | Se envían por orden, cada una con su clave; el servidor responde por línea; recién entonces el dispositivo cambia el estado y la cocina recibe los tickets |
| Reintento duplicado | La clave se reconoce (tabla temporal y clave permanente en la fila); no se crea una segunda ronda |
| Pasan más de 12 h | `410 expired_operation`; el usuario rehace la acción con una clave nueva |

La retención de claves (72 h) cubre la caducidad de la cola (12 h) más un margen de 24 h (ARQUITECTURA §7.1).
**Criterios**: AC-RT-01…15, AC-ORD-02, AC-ORD-10, AC-ORD-11.
