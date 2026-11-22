# Matriz de roles y permisos

Control de acceso basado en roles (RBAC) con alcance por sucursal (P-18). Complementa SEGURIDAD §3. Los permisos son datos: los roles base se **copian** al crear cada tenant y el administrador puede editarlos o crear roles nuevos; nadie puede otorgar permisos que él mismo no tiene.

## 1. Convenciones

| Código | Significado |
|---|---|
| `L` | Leer |
| `C` | Crear |
| `M` | Modificar |
| `E` | Eliminar o desactivar (nunca borrado físico en datos financieros) |
| `A` | Autorizar (aprobar con PIN lo que otro solicita) |
| `—` | Sin acceso |
| `(S)` | Solo sucursales asignadas |
| `(T)` | Todo el tenant |
| `(P)` | Solo registros propios (creados por el usuario) |

Formato de permiso: `modulo.recurso.accion`, por ejemplo `orders.order.create`. Alcance por sucursal: tabla `membership_branch_roles`.

## 2. Roles base del tenant (13)

| Cód. | Rol | Resumen | Alcance habitual |
|---|---|---|---|
| PRO | Propietario | Dueño del negocio. Todas las sucursales. No puede quedarse sin otro propietario ni ser desactivado por un administrador | (T) |
| ADM | Administrador | Gestiona el negocio día a día; no cambia al propietario | (T) |
| GER | Gerente / Supervisor | **Supervisor operativo de turno**: autoriza excepciones (anulaciones, descuentos, cortesías, reembolsos, diferencias de caja) dentro de su límite y supervisa sala, cocina y caja. No configura la sucursal | (S) |
| ENC | Encargado de sucursal | **Responsable de una sucursal**: todo lo del gerente, más la configuración local (mesas, estaciones, horarios, impresoras, disponibilidad), altas de personal operativo de su sucursal y mayor límite de autorización | (S) |
| MES | Mesero | Atiende mesas y pedidos | (S) |
| COC | Cocina | Prepara pedidos | (S) |
| CAJ | Cajero | Cobros y caja | (S) |
| REC | Recepcionista | Reservas, lista de espera y registro de clientes | (S) |
| INV | Encargado de inventario | Stock, recetas, mermas y recepción | (S) |
| COM | Encargado de compras | Proveedores y órdenes de compra | (S) |
| DEL | Encargado de delivery | Pedidos externos y repartidores | (S) |
| CON | Contador | Consulta financiera y gastos | (T) |
| AUD | Auditor | Solo lectura sobre todo, incluida la bitácora | (T) |

El Propietario (PRO) hereda todos los permisos del Administrador (ADM), incluidos los de autorización. Roles de plataforma (otra identidad): ver §8.

### 2.1 Diferencia entre gerente y encargado de sucursal

| Aspecto | GER | ENC | Justificación |
|---|---|---|---|
| Autorizar excepciones en su sucursal | Sí, hasta su límite (`role_permissions.limit_value`) | Sí, con límite mayor | Escalamiento natural: lo que excede al gerente lo resuelve el encargado, luego el administrador |
| Configurar mesas, estaciones, horarios e impresoras de la sucursal | No (solo lectura) | Sí | La configuración local es responsabilidad del encargado |
| Crear y desactivar personal operativo (mesero, cocina, cajero) | No | Sí, solo en su sucursal y sin roles administrativos | Evita que cualquier supervisor de turno cree usuarios |
| Cambiar disponibilidad ("agotado") | Sí | Sí | Necesario para operar |
| Ver costos y ganancias | Solo con `costs.view` / `profit.view`, de su sucursal | Ídem | Se otorgan por permiso, no por rol |
| Cambiar precios | No | No | Solo ADM y PRO (`menu.price.modify`) |

## 3. Matriz por módulo

### 3.1 Núcleo

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Configuración del restaurante | LCME | LCME | L | L(S) | — | — | — | — | — | — | — | L | L |
| Sucursales | LCME | LCM | L | L(S) | — | — | — | — | — | — | — | L | L |
| Usuarios | LCME | LCME¹ | L(S) | LC(S)² | — | — | — | — | — | — | — | — | L |
| Roles y permisos | LCME | LCME¹ | — | — | — | — | — | — | — | — | — | — | L |
| Dispositivos y terminales | LCME | LCME | L | L(S) | — | — | — | — | — | — | — | — | L |
| Bitácora de auditoría | L | L | L(S) | L(S) | — | — | — | — | — | — | — | — | L |
| Notificaciones (centro y reglas) | LCM | LCM | L(S) | L(S) | L(P) | L(P) | L(P) | L(P) | L(P) | L(P) | L(P) | L | L |
| Impresoras y estaciones | LCME | LCME | L | LM(S) | — | — | L | — | — | — | — | — | L |
| Suscripción del tenant (consulta) | L | L | — | — | — | — | — | — | — | — | — | — | — |
| Exportación de datos | C | C | — | — | — | — | — | — | — | — | — | C | C⁹ |

⁹ **Aprobado (M-9):** el auditor exporta con **datos sensibles excluidos o enmascarados por defecto** (teléfono, documento, correo, direcciones). Ver permiso `data.export_personal` (§4); el auditor no lo tiene.

¹⁰ Solo hasta su límite de autorización (`role_permissions.limit_value`); por encima aprueba ADM o PRO.

¹ No puede modificar al propietario ni otorgarse permisos que no tiene. ² Solo para su sucursal y roles operativos.

### 3.2 Mesas, menú y pedidos

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Salones y mesas (diseño) | LCME | LCME | LM | LM(S) | L | — | L | L | — | — | — | — | L |
| Sesión de mesa (abrir, mover, unir) | L | L | LCM | LCM(S) | LC(S)M(P) | — | L | LC | — | — | — | — | L |
| Categorías y productos | LCME | LCME | LM³ | LM³(S) | L | L | L | L | L | L | L | L | L |
| Disponibilidad ("agotado") | LM | LM | LM | LM(S) | LM(S) | LM(S) | L | — | LM | — | — | — | L |
| Precios | LM⁴ | LM⁴ | L | L(S) | L | — | L | — | — | L | — | L | L |
| Costo del producto y margen | L | L | L | L(S) | — | — | — | — | L | L | — | L | L |
| Pedido (crear, agregar, modificar antes de enviar) | L | L | LCM | LCM(S) | LCM(P) | L | LCM | — | — | — | LCM | L | L |
| Enviar ronda a cocina | — | — | C | C | C | — | C | — | — | — | C | — | — |
| Quitar ítem **antes** de enviar | — | — | M | M | M(P) | — | M | — | — | — | M | — | — |
| Cancelar ítem o pedido **después** de enviar | A | A | A | A | solicita | — | solicita | — | — | — | solicita | — | — |
| Reabrir cuenta cerrada | A | A | A | A | — | — | solicita | — | — | — | — | — | — |
| Transferir mesa a otro mesero | — | — | LCM | LCM(S) | solicita⁵ | — | — | — | — | — | — | — | L |

³ Gerente y encargado pueden cambiar disponibilidad y descripciones, **no** precios. ⁴ Cambio de precio exige permiso `menu.price.modify` y queda en auditoría. ⁵ El mesero puede transferir sus mesas si el administrador le concede `floor.session.transfer`.

### 3.3 Cocina (KDS)

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Tickets de cocina (ver) | L | L | L | L(S) | L(P)⁶ | L(S) | — | — | — | — | L | — | L |
| Cambiar estado de ítem (recibido, preparando, listo) | — | — | M | M | — | M(S) | — | — | — | — | — | — | — |
| Prioridad y alertas | — | — | M | M | — | M | — | — | — | — | — | — | — |
| Estaciones y tiempos objetivo | LCME | LCME | LM | LM(S) | — | L | — | — | — | — | — | — | L |

⁶ El mesero ve el estado de **sus** pedidos y recibe el aviso "listo", no la pantalla de cocina completa. Cocina no ve información financiera ni de caja.

### 3.4 POS y caja

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cuentas abiertas (consulta) | L | L | L | L(S) | L(P) | — | L | — | — | — | L | L | L |
| Registrar pago (efectivo, tarjeta, QR, transferencia) | — | — | C | C | — | — | C | — | — | — | C⁸ | — | — |
| Dividir cuenta y pagos parciales | — | — | C | C | — | — | C | — | — | — | — | — | — |
| Propina | — | — | C | C | — | — | C | — | — | — | — | — | — |
| Descuento hasta el tope | — | — | C | C | — | — | C | — | — | — | C | — | — |
| Descuento sobre el tope / cortesía | A | A | A | A | solicita | — | solicita | — | — | — | — | — | — |
| Reembolso o devolución | A | A | A | A | — | — | solicita | — | — | — | — | — | — |
| Anular pago o comprobante | A | A | A | A | — | — | solicita | — | — | — | — | — | — |
| Comprobante interno (emitir, reimprimir) | — | — | C | C | — | — | C | — | — | — | C | L | L |
| Sesión de caja: abrir | — | — | C | C | — | — | C | — | — | — | — | — | — |
| Sesión de caja: movimientos (ingreso, retiro, gasto) | — | — | C | C | — | — | C | — | — | — | — | — | — |
| Sesión de caja: cerrar | — | — | M | M | — | — | M(P) | — | — | — | — | — | — |
| Cierre con diferencia (autorizar) | A | A | A | A | — | — | — | — | — | — | — | — | — |
| Historial de sesiones y reportes Z/X | L | L | L(S) | L(S) | — | — | L(P) | — | — | — | — | L | L |

⁸ **Aprobado (M-8):** DEL solo registra cobros de pedidos `delivery` y `takeaway`; el servidor rechaza cobrar un pedido de salón.

Separación de funciones: nadie autoriza lo que él mismo solicitó (regla SoD-1, §6).

**Propietario y administrador en caja.** Por defecto PRO y ADM **no cobran ni abren caja**: sus celdas operativas están vacías para conservar el mínimo privilegio. En un negocio pequeño donde el dueño atiende la caja, se le asigna **además** el rol CAJ en esa sucursal (los roles se suman, `membership_branch_roles`). SoD-1 se evalúa por acción, no por persona: el dueño que cobró no puede autorizar su propio reembolso (salvo O-19). Alternativa descartada: darles `pos.*` directamente, porque mezcla cobrar y autorizar en un solo rol por defecto (propuesta M-1, §11).

### 3.5 Inventario, compras y gastos

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Almacenes y unidades | LCME | LCME | L | L(S) | — | — | — | — | LCM(S) | L | — | L | L |
| Ingredientes e inventario | LCME | LCME | L | L(S) | — | L | — | — | LCME(S) | L | — | L | L |
| Recetas | LCM | LCM | L | L(S) | — | L | — | — | LCM | — | — | L | L |
| Movimientos de stock (consulta) | L | L | L | L(S) | — | — | — | — | L(S) | L | — | L | L |
| Entrada manual, merma, ajuste | C | C | C | C(S) | — | — | — | — | C(S) | — | — | — | — |
| Ajuste sobre el umbral | A | A | A | A | — | — | — | — | solicita | — | — | — | — |
| Transferencia entre almacenes o sucursales | C | C | A | A(S) | — | — | — | — | C | — | — | — | L |
| Proveedores | LCME | LCME | L | L(S) | — | — | — | — | L | LCME | — | L | L |
| Órdenes de compra | LCM | LCM | L | L(S) | — | — | — | — | L | LCM | — | L | L |
| Recepción de mercadería | — | C | — | C(S) | — | — | — | — | C(S) | L | — | — | L |
| Pago a proveedor: proponer | LC | LC | — | — | — | — | — | — | — | LC | — | LC | L |
| Pago a proveedor: aprobar | A | A | — | — | — | — | — | — | — | — | — | — | — |
| Pago a proveedor: ejecutar | C | C | — | — | — | — | — | — | — | — | — | C | — |
| Gastos: registrar | LCM | LCM | LC(S) | LC(S) | — | — | — | — | — | — | — | LC | L |
| Gastos: aprobar | A | A | A(S)¹⁰ | A(S)¹⁰ | — | — | — | — | — | — | — | — | — |
| Gastos: pagar | C | C | — | — | — | — | — | — | — | — | — | C | — |
| Caja chica | LCM | LCM | LC(S) | LC(S) | — | — | C | — | — | — | — | L | L |

### 3.6 Reservas, clientes y delivery

| Recurso | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Reservas y lista de espera | L | LCM | LCM | LCM(S) | L | — | L | LCM | — | — | — | — | L |
| Clientes | LCME | LCME | LCM | LCM(S) | L | — | L | LC | — | — | LC | L | L |
| Fidelización (puntos, niveles, cupones) | LCM | LCM | LCM | LC(S) | L | — | L | L | — | — | — | L | L |
| Datos personales sensibles (exportar) | C | C | — | — | — | — | — | — | — | — | — | — | — |
| Pedidos de delivery y para llevar | L | L | LCM | LCM(S) | — | L | LC | — | — | — | LCM | L | L |
| Zonas de entrega y tarifas | LCME | LCME | LM | LM(S) | — | — | — | — | — | — | LM | — | L |
| Repartidores y asignación | LCM | LCM | LCM | LCM(S) | — | — | — | — | — | — | LCM | — | L |
| Menú QR (configuración) | LCM | LCM | LM | LM(S) | — | — | — | — | — | — | — | — | L |

### 3.7 Reportes

| Reporte | PRO | ADM | GER | ENC | MES | COC | CAJ | REC | INV | COM | DEL | CON | AUD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ventas y operación de la sucursal | L(T) | L(T) | L(S) | L(S) | L(P) | — | L(P) | — | — | — | L(S) | L(T) | L(T) |
| Ventas de otras sucursales | L | L | — | — | — | — | — | — | — | — | — | L | L |
| Consolidado multi-sucursal | L | L | — | — | — | — | — | — | — | — | — | L | L |
| Rentabilidad y margen | L | L | L(S)⁷ | L(S)⁷ | — | — | — | — | — | — | — | L | L |
| Estado de resultados (P&L estimado) | L | L | — | — | — | — | — | — | — | — | — | L | L |
| Inventario y mermas | L | L | L(S) | L(S) | — | — | — | — | L(S) | L | — | L | L |
| Personal (ventas por mesero, anulaciones) | L | L | L(S) | L(S) | L(P) | — | L(P) | — | — | — | — | — | L |

⁷ Requiere `profit.view`; por defecto lo tienen gerente y encargado solo para su sucursal.

## 4. Permisos especiales

Los códigos se muestran abreviados. En el catálogo `permissions` llevan siempre el prefijo del módulo y siguen el formato `modulo.recurso.accion` (por ejemplo `pos.discount.apply`, `pos.discount.authorize`, `orders.item.cancel_after_send`, `pos.refund.authorize`, `inventory.stock.adjust`, `reports.profit.view`).

| Permiso | Qué permite | Por defecto | PIN de supervisor | Auditoría |
|---|---|---|---|---|
| `costs.view` | Ver costos y márgenes del producto | PRO, ADM, GER, ENC, INV, COM, CON, AUD | No | Lectura sensible |
| `profit.view` | Ver ganancias y P&L | PRO, ADM, CON, AUD (GER/ENC: su sucursal) | No | Lectura sensible |
| `menu.price.modify` | Cambiar precios | PRO, ADM | No | Siempre |
| `discount.apply` | Aplicar descuento hasta el tope configurado | CAJ, GER, ENC, DEL | No | Siempre |
| `discount.authorize` | Aprobar descuentos sobre el tope y cortesías | ADM, GER, ENC | **Sí** | Siempre |
| `order.item.cancel_after_send` | Solicitar la cancelación de un ítem ya enviado | MES, CAJ, DEL | No | Siempre |
| `order.cancel.authorize` | Aprobar la cancelación de ítems o pedidos enviados a cocina | ADM, GER, ENC | **Sí** | Siempre |
| `bill.reopen.authorize` | Reabrir una cuenta cerrada | ADM, GER, ENC | **Sí** | Siempre |
| `refund.request` / `refund.authorize` | Solicitar / aprobar reembolsos | CAJ / ADM, GER, ENC | Sí (aprobación) | Siempre |
| `payment.void.authorize` | Anular un pago o un comprobante | ADM, GER, ENC | **Sí** | Siempre |
| `stock.adjust` | Registrar ajuste o merma | INV, ADM, PRO, GER, ENC | No | Siempre |
| `stock.adjust.authorize` | Aprobar ajustes sobre el umbral de valor | ADM, GER, ENC | **Sí** | Siempre |
| `cash.close` | Cerrar su propia caja | CAJ, GER, ENC | No | Siempre |
| `cash.close.difference.authorize` | Aprobar cierre con diferencia sobre la tolerancia | ADM, GER, ENC | **Sí** | Siempre |
| `sales.other_branches.view` | Ver ventas de otras sucursales | PRO, ADM, CON, AUD | No | Lectura sensible |
| `floor.session.transfer` | Transferir mesas a otro mesero | GER, ENC (MES opcional) | No | Siempre |
| `users.manage_roles` | Crear usuarios y asignar roles | PRO, ADM | No | Siempre |
| `data.export` | Exportar datos **con datos personales enmascarados** (teléfono, documento, correo, dirección) | PRO, ADM, CON, AUD | No | Siempre |
| `data.export_personal` | Exportar con datos personales sin enmascarar (exige motivo y queda registrado) | PRO, ADM | No (motivo obligatorio) | Siempre |
| `expenses.expense.approve` | Aprobar gastos (hasta el límite del rol) | PRO, ADM, GER, ENC | **Sí** | Siempre |
| `expenses.expense.pay` | Pagar gastos aprobados | PRO, ADM, CON | No | Siempre |
| `purchasing.supplier_payment.approve` / `.pay` | Aprobar / ejecutar pagos a proveedores | PRO, ADM / PRO, ADM, CON | Sí (aprobar) | Siempre |
| `devices.manage` | Vincular y revocar terminales | PRO, ADM | No | Siempre |

Valores de tope y umbral (porcentaje de descuento sin PIN, tolerancia de caja, monto de ajuste) son **configuración del tenant** (O-10).

### 4.1 Seguridad a nivel de campo

Un permiso de lectura sobre un recurso no implica ver todos sus campos. El serializador omite estos campos si el usuario no tiene el permiso indicado:

| Campo | Recursos | Permiso necesario |
|---|---|---|
| `estimated_cost`, `unit_cost`, `avg_cost`, `food_cost`, margen | Productos, recetas, ingredientes, compras, reportes | `costs.view` |
| Ganancia, utilidad, P&L, rentabilidad | Reportes | `profit.view` |
| Teléfono, documento, correo del empleado | `employee_profiles` | `core.user.view` |
| Datos personales de clientes | `customers` | `crm.customer.view_personal` (exportarlos exige `data.export`) |
| Importes de venta | Pantallas de cocina | Nunca (cocina no los recibe, SoD-4) |

Por eso Cocina puede **leer** recetas e ingredientes sin ver costos.

## 5. Alcance por sucursal

| Regla | Detalle |
|---|---|
| RB-1 | Un usuario tiene roles por sucursal: `membership_branch_roles(membership, branch, role)`. Puede tener distinto rol en cada una |
| RB-2 | `all_branches` (acceso a todas las sucursales, actuales y futuras) solo se asigna a PRO y, opcionalmente, ADM, CON y AUD |
| RB-3 | La sucursal activa viaja en la petición y se valida contra las asignaciones; el servidor rechaza el resto |
| RB-4 | Reportes consolidados y "ventas de otras sucursales" requieren un permiso de alcance `(T)` |
| RB-5 | Al quitar una sucursal a un usuario, sus sesiones y WebSockets de esa sucursal se cierran |
| RB-6 | Un pedido pertenece a una sucursal. No cambia de sucursal; si hace falta, se cancela y se crea otro |
| RB-7 | Una autorización solo es válida si el autorizador tiene el permiso `*.authorize` **en la sucursal del pedido o de la caja** (`approvals.branch_id`). El propietario con `all_branches` autoriza en todas |
| RB-8 | Un usuario con roles distintos en distintas sucursales ve el menú y recibe eventos de cada sucursal según el rol que tiene **allí**; los permisos nunca se combinan entre sucursales |

## 6. Reglas de coherencia

| ID | Regla | Verificación |
|---|---|---|
| SoD-1 | Quien solicita una autorización **no puede autorizarla él mismo**, aunque tenga el permiso. Excepción opcional y desactivada por defecto: `self_authorization_limit` (O-19) permite que un supervisor se autorice importes bajos con registro de severidad alta y aviso al propietario. Alternativa recomendada con un único supervisor: **aprobación remota** por otra persona con el permiso (SoD-12) | Prueba de servicio |
| SoD-2 | Un cajero no puede cerrar la caja de otro, ni abrir una caja ya abierta | Restricción única + permiso |
| SoD-3 | Quien registra un ajuste de stock sobre el umbral no lo aprueba | Prueba de servicio |
| SoD-4 | Cocina no tiene ningún permiso `pos.*` ni `costs.*` ni `profit.*` | Prueba de matriz |
| SoD-5 | Un administrador no puede modificar los permisos del propietario ni quitarse a sí mismo el último permiso de administración | Prueba |
| SoD-6 | Debe existir siempre al menos un propietario activo por tenant | Restricción en el servicio |
| SoD-7 | Un rol no puede otorgar permisos que su titular no posee | Prueba |
| SoD-8 | Los permisos `*.authorize` nunca se asignan por defecto al mesero, a cocina ni al cajero | Prueba de matriz |
| SoD-9 | El auditor tiene solo permisos `L` (y `C` en exportaciones) | Prueba |
| SoD-10 | Ningún rol de tenant tiene permisos `platform.*` | Prueba |
| SoD-11 | El autorizador debe tener el permiso en la sucursal de la operación (RB-7) | Prueba de servicio |
| SoD-12 | La aprobación remota requiere que el aprobador inicie sesión con su propia identidad y use su propio PIN; nunca se comparten PIN | Prueba de servicio |
| SoD-13 | Un rol personalizado no puede otorgar permisos que su creador no posee, ni `platform.*`, ni quitar los permisos del rol Propietario | Prueba de servicio |
| SoD-14 | Quien registra un gasto o propone un pago a proveedor no lo aprueba; quien lo aprueba no lo paga. Solo se relaja bajo el umbral `expense_auto_approve_limit` (por defecto 0) | `CHECK` en base de datos y prueba de servicio |

## 7. Menú, backend y matriz: una sola fuente

El menú agrupado es el mismo para todos; **cada entrada declara los permisos que la hacen visible** y el módulo que la habilita. La visibilidad es solo ayuda: el backend verifica siempre (SEGURIDAD §3.2). Para que matriz, backend y menú no diverjan (P-30), existe un **catálogo de permisos versionado** (`permissions.yml`) del que se generan los roles base, los metadatos del menú, la prueba rol × endpoint y la prueba rol × canal WebSocket.

| Entrada del menú | Visible con (cualquiera de) | Módulo |
|---|---|---|
| Dashboard Admin | `reports.sales.view` | `reports` |
| Punto de Venta POS | `pos.payment.create`, `pos.account.view` | `pos` |
| Mesas y Salón | `floor.table.view` | `floor` |
| Editor Visual de Salón | `floor.layout.manage` | `floor` |
| Reservas & Espera | `reservations.reservation.view` | `reservations` |
| Delivery & Para Llevar | `delivery.order.view` | `delivery` |
| Cocina KDS | `kds.ticket.view` | `kds` |
| Administración de Menú | `menu.catalog.view` | `menu` |
| Inventario / Recetas | `inventory.stock.view`, `inventory.recipe.view` | `inventory` |
| Compras y Proveedores | `purchasing.po.view` | `purchasing` |
| Clientes CRM | `crm.customer.view` | `crm` |
| Notificaciones | `core.notification.view` | `core` |
| Reportes Financieros | `reports.financial.view` | `reports` |
| Gastos Operativos | `expenses.expense.view` | `expenses` |
| Apertura de Caja | `pos.session.open` | `pos` |
| Cierre de Caja | `pos.session.close`, `pos.session.view` | `pos` |
| Autorizaciones | cualquier `*.authorize` | según el permiso |
| Impresoras | `printing.printer.view` | `pos` |
| Usuarios y Roles | `core.user.view` | `core` |
| Auditoría | `core.audit.view` | `core` |
| Configuración General | `core.settings.view` | `core` |
| Mi Suscripción | `core.subscription.view` | `core` |

Reglas: (1) una entrada sin permisos asignados a ningún rol falla la prueba de catálogo; (2) un permiso del catálogo sin endpoint falla la prueba; (3) un endpoint sin permiso declarado falla la prueba; (4) un módulo no habilitado oculta su menú y devuelve `403 module_not_enabled`.

## 8. Roles de plataforma (identidad distinta)

| Rol | Alcance | Permisos clave |
|---|---|---|
| Superadmin | Plataforma | `platform.*` completo |
| Cobranza | Suscripciones y pagos | `platform.subscription.view`, `platform.payment.register`, `platform.payment.void` (con motivo) |
| Soporte | Tenants y tickets | `platform.tenant.view`, `platform.ticket.*`, `platform.support.impersonate` (solo si se aprueba O-11) |
| Auditor de plataforma | Solo lectura | `platform.audit.view`, `platform.*.view` |

Todos los accesos de plataforma a datos de un tenant se registran en `platform_audit_log`.

## 9. Mapeo con los diseños

| Rol en la pantalla de RBAC (#15) | Rol base |
|---|---|
| Admin | ADM (y PRO) |
| Cajero | CAJ |
| Mesero | MES |
| Chef KDS | COC |
| Almacén | INV |

Los roles GER, ENC, REC, COM, DEL, CON y AUD requieren añadirse a la pantalla (ajuste #15 del INVENTARIO_PANTALLAS).

## 10. Criterios de aceptación

| ID | Criterio |
|---|---|
| AC-RBAC-01 | **Dado** un mesero asignado a la sucursal A, **cuando** pide un pedido de la sucursal B, **entonces** recibe `404`. |
| AC-RBAC-02 | **Dado** un cajero, **cuando** intenta anular un pago, **entonces** se crea una solicitud pendiente y no se anula nada hasta que un `payment.void.authorize` ingresa su PIN. |
| AC-RBAC-03 | **Dado** que el gerente solicitó una cortesía, **cuando** intenta autorizarla él mismo, **entonces** el sistema rechaza (SoD-1). |
| AC-RBAC-04 | **Dado** un usuario cuyo rol cambia, **cuando** tiene una sesión activa, **entonces** sus permisos se actualizan en menos de 5 segundos y el menú y el WebSocket se ajustan. |
| AC-RBAC-05 | **Dado** el rol Cocina, **cuando** se enumeran sus permisos efectivos, **entonces** no hay ninguno de `pos.*`, `costs.*`, `profit.*` (SoD-4). |
| AC-RBAC-06 | **Dado** un administrador, **cuando** intenta asignar un permiso que no posee, **entonces** la operación falla (SoD-7). |
| AC-RBAC-07 | **Dado** el único propietario, **cuando** se intenta desactivarlo, **entonces** el sistema lo impide (SoD-6). |
| AC-RBAC-08 | **Dado** un tenant sin el módulo `inventory`, **cuando** cualquier rol llama a un endpoint de inventario, **entonces** recibe `403 module_not_enabled`. |
| AC-RBAC-09 | **Dado** la matriz de esta sección, **cuando** se ejecuta la prueba generada (cada rol × cada endpoint), **entonces** coincide exactamente con los permisos esperados. |
| AC-RBAC-10 | **Dado** un supervisor que es el único presente y solicita una anulación, **cuando** intenta autorizarla, **entonces** se rechaza (SoD-1) salvo `self_authorization_limit`; **y cuando** un propietario con sesión propia la aprueba de forma remota con su PIN, **entonces** se ejecuta y ambos quedan registrados. |
| AC-RBAC-11 | **Dado** un gerente de la sucursal A que no tiene el permiso en la sucursal B, **cuando** intenta autorizar una operación de B, **entonces** se rechaza (RB-7). |
| AC-RBAC-12 | **Dado** el rol Cocina con lectura de recetas, **cuando** pide una receta, **entonces** la respuesta no contiene costos (campos de §4.1). |
| AC-RBAC-13 | **Dado** el catálogo de permisos, **cuando** se genera la prueba, **entonces** la matriz de este documento, los endpoints y el menú coinciden; cualquier diferencia falla el CI. |
| AC-RBAC-14 | **Dado** un administrador que crea un rol personalizado con un permiso que no posee, **cuando** guarda, **entonces** se rechaza (SoD-13). |
| AC-RBAC-15 | **Dado** un encargado de delivery, **cuando** intenta cobrar un pedido de salón, **entonces** el servidor lo rechaza; cobrar un pedido `delivery` funciona. |
| AC-RBAC-16 | **Dado** un auditor, **cuando** exporta clientes, **entonces** teléfono, documento, correo y dirección salen enmascarados y no puede solicitar la versión sin enmascarar. |
| AC-RBAC-17 | **Dado** un contador que registró un gasto, **cuando** intenta aprobarlo, **entonces** se rechaza (SoD-14); **y cuando** el administrador lo aprueba, **entonces** el contador puede pagarlo, pero el administrador no. |

## 11. Auditoría de la matriz: propuestas y justificación

Nada de lo siguiente cambia permisos sin justificación. El estado es **propuesta** hasta su aprobación; las que ya están reflejadas arriba se indican.

| # | Hallazgo | Propuesta | Alternativa | Estado |
|---|---|---|---|---|
| M-1 | PRO y ADM no tenían permisos de caja; un dueño que atiende la caja no podía cobrar | Roles aditivos: asignarle además CAJ en esa sucursal | Dar `pos.*` a PRO/ADM por defecto | Propuesta; reflejada en la nota de §3.4 |
| M-2 | GER y ENC eran casi idénticos | Diferencias en §2.1 (configuración local, altas de personal, límite) | Fusionar ambos roles | Propuesta; reflejada |
| M-3 | Con un solo supervisor, SoD-1 lo bloquea o induce a compartir PIN | Aprobación remota (SoD-12) y autoaprobación configurable de bajo importe, desactivada por defecto (O-19) | Autoaprobación libre | Propuesta; reflejada en SoD-1 |
| M-4 | Autorizaciones en distintas sucursales no estaban acotadas | RB-7 y RB-8 | — | Propuesta; reflejada |
| M-5 | Lectura de recetas por Cocina podía exponer costos | Seguridad a nivel de campo (§4.1) | Quitar la lectura de recetas a Cocina | Propuesta; reflejada |
| M-6 | Roles personalizados sin reglas | SoD-13, edición con advertencias de riesgo, no eliminar roles en uso | — | Propuesta; reflejada |
| M-7 | Matriz, backend y menú podían diverger | Catálogo versionado y pruebas generadas (P-30) | Mantener tres listas a mano | Propuesta; reflejada en §7 |
| M-8 | DEL puede registrar cobros sin acotar a su canal | Acotar `pos.payment.create` de DEL a pedidos `delivery` y `takeaway` | Dejarlo abierto | **Aprobada (2026-11-22)** y aplicada |
| M-9 | AUD puede exportar datos personales (`data.export`) | Datos sensibles excluidos o enmascarados por defecto; `data.export_personal` solo PRO y ADM | Mantener | **Aprobada (2026-11-22)** y aplicada |
| M-10 | CON crea y paga gastos y pagos a proveedores | Separar registro, aprobación y pago, con SoD-14 | Mantener | **Aprobada (2026-11-22)** y aplicada |
