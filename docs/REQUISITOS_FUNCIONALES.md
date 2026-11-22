# Requisitos funcionales y no funcionales

Cada requisito tiene identificador `RF-<módulo>-<n>`, fase de implementación, pantalla de referencia (INVENTARIO_PANTALLAS) y la regla o documento que lo detalla. **Ninguno está implementado**: los diseños son solo referencia. Prioridad: P0 = MVP (fases 1–4), P1 = fases 5 y 7, P2 = fase 6 y posteriores.

## 1. Plataforma (superadmin)

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-PLT-01 | Iniciar sesión como superadmin con 2FA | 1 | P0 | #12 | SEGURIDAD §2 |
| RF-PLT-02 | Crear, editar, activar, suspender y desactivar restaurantes | 1 | P0 | #2, #3 | RN-SUB-11 |
| RF-PLT-03 | Asistente de alta de tenant: negocio, plan y límites, módulos, administrador | 1 | P0 | #3 | F1 |
| RF-PLT-04 | Crear y editar planes con módulos, límites, ciclos y prueba; precios configurables | 1 | P0 | #4 | MODELO_NEGOCIO §3 |
| RF-PLT-05 | Asignar y cambiar el plan de un tenant con validación de límites | 1 | P0 | #2, #4 | RN-SUB-13 |
| RF-PLT-06 | Habilitar y deshabilitar módulos y add-ons por tenant | 1 | P0 | #3, #4 | RN-MOD |
| RF-PLT-07 | Definir límites de uso por plan y por tenant | 1 | P0 | #4 | RN-MOD-5 |
| RF-PLT-08 | Cartera de suscripciones: vencimientos, gracia, estados | 1 | P0 | #5 | RN-SUB |
| RF-PLT-09 | Registrar, consultar y anular pagos de suscripción manuales | 1 | P0 | #5 | RN-SUB-9/10 |
| RF-PLT-10 | Verificar o rechazar pagos reportados por tenants | 1 | P0 | #5 | F2 |
| RF-PLT-11 | Política de vencimiento configurable (avisos, gracia, modo posterior) | 1 | P0 | #5 | RN-SUB |
| RF-PLT-12 | Aprobar o rechazar extensiones de gracia | 1 | P0 | #5 | RN-SUB-12 |
| RF-PLT-13 | Consultar actividad, número de empleados y sucursales por tenant | 1 | P0 | #2 | — |
| RF-PLT-14 | Dashboard global: tenants, estados, cobranza (cifras reales cuando existan pagos) | 7 | P1 | #1 | MODELO_NEGOCIO §8 |
| RF-PLT-15 | Auditoría de plataforma | 2 | P1 | (no diseñada) | SEGURIDAD §8 |
| RF-PLT-16 | Gestión de soporte y tickets | 8 | P2 | (no diseñada) | — |
| RF-PLT-17 | Sesión de soporte de solo lectura con `support_grant` (si se aprueba) | 1 | Pendiente | #2 | SEGURIDAD §10, O-11 |
| RF-PLT-18 | Tipo de cambio referencial configurable para equivalencias | 1 | P0 | #4, #5 | MODELO_NEGOCIO §7 |
| RF-PLT-19 | Aprovisionamiento de tenant en una transacción, idempotente y recuperable | 1 | P0 | #3 | F1, P-21 |
| RF-PLT-20 | Roles de base de datos con privilegios mínimos y puentes controlados | 0–1 | P0 | — | MODELO_MULTI_TENANT §4 |

## 2. Suscripción desde el tenant

| ID | Requisito | Fase | Prio. | Pantalla |
|---|---|---|---|---|
| RF-SUB-01 | Mostrar avisos de vencimiento y estado a administradores | 1 | P0 | #11, #36 |
| RF-SUB-02 | Portal de acceso restringido con datos de pago, reporte de pago y solicitud de extensión | 1 | P0 | #6–#8 |
| RF-SUB-03 | Mostrar plan, uso contra límites, módulos y pagos | 2 | P1 | #11 |
| RF-SUB-04 | Exportar los datos del tenant en cualquier estado | 1 | P0 | (flujo no diseñado) |
| RF-SUB-05 | Reactivación inmediata al verificar el pago, sin reiniciar terminales | 1 | P0 | #9, #10 |
| RF-SUB-06 | Aplicar las restricciones de RN-SUB-6 en backend y en interfaz | 1 | P0 | — |

## 3. Núcleo del restaurante

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-COR-01 | Iniciar sesión con correo y contraseña; 2FA para roles altos | 1 | P0 | #12 | SEGURIDAD §2 |
| RF-COR-02 | Terminales vinculadas y acceso por PIN para sala | 1 | P0 | #12 | SEGURIDAD §2.3 |
| RF-COR-03 | Recuperación de contraseña e invitación de empleados | 1 | P0 | #12 | SEGURIDAD §2.2 |
| RF-COR-04 | Elegir sucursal tras iniciar sesión | 1 | P0 | (no diseñada) | MODELO_MULTI_TENANT §8 |
| RF-COR-05 | Asistente de configuración inicial (8 pasos, omisibles) | 2 | P0 | #13 | F3 |
| RF-COR-06 | Datos del negocio y gestión de sucursales | 2 | P0 | #14 | — |
| RF-COR-07 | Gestión de usuarios con roles por sucursal | 2 | P0 | #15 | MATRIZ_ROLES_PERMISOS |
| RF-COR-08 | Roles personalizados y permisos especiales | 2 | P0 | #15 | MATRIZ §4 |
| RF-COR-09 | Bitácora de auditoría con filtros y exportación | 2 | P1 | #16 | SEGURIDAD §8 |
| RF-COR-10 | Centro de notificaciones por rol y sucursal | 3 | P1 | #37 | TIEMPO_REAL §9 |
| RF-COR-11 | Búsqueda global (`Ctrl+K`) dentro del tenant y las sucursales permitidas | 2 | P1 | shell | — |
| RF-COR-12 | Internacionalización: español, estructura para otros idiomas | 0 | P0 | — | A-10 |
| RF-COR-13 | Zonas horarias y monedas por tenant | 1 | P0 | #14 | A-04 |
| RF-COR-14 | Identidad global mínima, perfiles de empleado y membresías por tenant | 1 | P0 | #12, #15 | MODELO_DATOS §3 |
| RF-COR-15 | Catálogo de permisos como fuente única de roles, menú y pruebas | 1–2 | P0 | #15 | MATRIZ §7 |

## 4. Menú y salón

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-MEN-01 | Categorías: crear, editar, ordenar, activar | 2 | P0 | #17 | — |
| RF-MEN-02 | Productos con precio, costo estimado, estación, impuesto, tiempo de preparación | 2 | P0 | #17 | MODELO_DATOS §4 |
| RF-MEN-03 | Variantes (tamaño, presentación) | 2 | P0 | #17 | — |
| RF-MEN-04 | Grupos de modificadores obligatorios y opcionales con costo | 2 | P0 | #17 | RN-CAT-5 |
| RF-MEN-05 | Disponibilidad por sucursal, horario y canal; marcar agotado | 2 | P0 | #17 | RN-CAT-3 |
| RF-MEN-06 | Precios por canal y horario | 2 | P0 | #17 | RN-CAT-1 |
| RF-MEN-07 | Combos y promociones | 2 | P1 | #17 | RN-CAT-8 |
| RF-MES-01 | Editor visual de salones y mesas (arrastrar, capacidad, forma) | 3 | P0 | #18 | — |
| RF-MES-02 | Mapa de mesas en tiempo real para el mesero | 3 | P0 | #19, #20 | RN-MES |
| RF-MES-03 | Abrir, unir, separar, transferir y limpiar mesas | 3 | P0 | #21 | RN-MES-1…10 |
| RF-MES-04 | Asignación de meseros; modalidad asignada o compartida | 3 | P0 | #21 | RN-MES-3 |

## 5. Pedidos, cocina y notificaciones

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-PED-01 | Crear pedido en salón y para llevar; variantes, modificadores, observaciones, alergias | 3 | P0 | #22, #23 | RN-ORD |
| RF-PED-02 | Enviar rondas a cocina, división por estación | 3 | P0 | #22 | RN-ORD-4 |
| RF-PED-03 | Modificar tras enviar sin cambios silenciosos | 3 | P0 | #27 | RN-ORD-5 |
| RF-PED-04 | Anulación por etapas con autorización y motivo, según el estado real de cocina | 3 | P0 | #33 | RN-ORD-7, RN-ORD-17 |
| RF-PED-05 | Estados independientes de pedido, pago, preparación, mesa y caja | 3 | P0 | #27 | RN-ORD §5.1 |
| RF-PED-06 | Historial de cambios del pedido | 3 | P0 | #27 | `order_events` |
| RF-PED-07 | Pedir cuenta y notificar a caja | 3 | P0 | #19 | RN-MES-6 |
| RF-PED-08 | Lista de comandas activas y pase de cocina del mesero | 3 | P1 | (no diseñada) | — |
| RF-PED-09 | Turnos y actividad del personal | 3 | P1 | #24 | — |
| RF-PED-10 | Comandas encoladas sin conexión con resultado por línea y estados visibles honestos | 3 | P1 | #34 | RN-OFF |
| RF-PED-11 | Cierre operativo del pedido con seis conceptos separados | 3–4 | P0 | #27 | RN-ORD-16 |
| RF-KDS-01 | Pantalla de cocina en tiempo real con tickets por estación | 3 | P0 | #25, #26 | RN-KDS |
| RF-KDS-02 | Cambiar el estado por ítem; preparación parcial | 3 | P0 | #25 | RN-KDS-2 |
| RF-KDS-03 | Alertas: nueva, modificada, cancelada, atrasada, prioritaria, lista | 3 | P0 | #25, #26 | TIEMPO_REAL §4 |
| RF-KDS-04 | Tiempos objetivo configurables por estación y producto | 3 | P0 | #25 | RN-KDS-6 |
| RF-KDS-05 | Modo quiosco sin shell para pantallas de cocina | 3 | P0 | #25 | — |
| RF-KDS-06 | Recepción operativa del ticket distinta del acuse técnico; confirmación de cambios y cancelaciones | 3 | P0 | #25, #26 | TIEMPO_REAL §5.1 |
| RF-NOT-01 | Notificación al mesero cuando un ítem o ticket queda listo | 3 | P0 | #19 | TIEMPO_REAL §4 |
| RF-NOT-02 | Configurar impresoras, rutas y estaciones | 4 | P1 | #38 | ARQUITECTURA §11 |
| RF-NOT-03 | Imprimir comanda y comprobante (navegador o agente local) | 4 | P1 | #38 | O-09 |

## 6. POS y caja

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-POS-01 | Consultar cuentas por mesa, número o cliente | 4 | P0 | #28 | — |
| RF-POS-02 | Cobrar con efectivo, tarjeta, QR, transferencia y otros (registro manual) | 4 | P0 | #29 | RN-PAG-3 |
| RF-POS-03 | Pagos parciales y combinados | 4 | P0 | #29 | RN-PAG-4 |
| RF-POS-04 | Dividir cuenta por productos, cantidades, personas y porcentajes | 4 | P0 | #29 | RN-PAG-5 |
| RF-POS-05 | Propinas separadas | 4 | P0 | #29 | RN-PAG-14 |
| RF-POS-06 | Descuentos con tope y autorización | 4 | P0 | #29, #33 | RN-PAG-8 |
| RF-POS-07 | Impedir cobros duplicados y sobrepagos | 4 | P0 | #29 | RN-PAG-1, RN-PAG-6 |
| RF-POS-08 | Comprobante interno numerado (impresión, PDF) | 4 | P0 | #29, #30 | RN-PAG-11 |
| RF-POS-09 | Reembolsos y anulaciones con autorización | 4 | P0 | #33 | RN-PAG-7, RN-PAG-9 |
| RF-POS-10 | Historial de transacciones | 4 | P0 | #28 | — |
| RF-POS-11 | Reembolsos por método (efectivo, tarjeta, QR, transferencia); solo el efectivo afecta el cajón | 4 | P0 | #33 | RN-PAG-16 |
| RF-CAJ-01 | Apertura de caja con conteo por denominación | 4 | P0 | #31 | RN-CAJ-2 |
| RF-CAJ-02 | Ingresos, retiros y gastos de caja | 4 | P0 | #32 | RN-CAJ-3 |
| RF-CAJ-03 | Cierre con conteo, diferencia y autorización | 4 | P0 | #32 | RN-CAJ-5/6 |
| RF-CAJ-04 | Reportes X y Z internos | 4 | P0 | #32 | RN-CAJ-9 |
| RF-CAJ-05 | Varias cajas y turnos por sucursal | 4 | P0 | #31 | RN-CAJ-1 |
| RF-CAJ-07 | Conteo de apertura y cierre por denominación y fórmula única de efectivo esperado | 4 | P0 | #31, #32 | RN-CAJ-4, 13 |
| RF-CAJ-06 | Cola de autorizaciones de supervisor y aprobación remota (motor en fase 3; aprobaciones financieras en fase 4) | 3–4 | P0 | #33 | F7 |

## 7. Inventario, compras y gastos

| ID | Requisito | Fase | Prio. | Pantalla | Detalle |
|---|---|---|---|---|---|
| RF-INV-01 | Ingredientes, almacenes y unidades con conversiones | 5 | P1 | #39 | RN-INV-5 |
| RF-INV-02 | Recetas versionadas y costo del plato | 5 | P1 | #40 | RN-INV-7 |
| RF-INV-03 | Consumo automático al enviar a cocina | 5 | P1 | — | RN-INV-2 |
| RF-INV-04 | Movimientos: entrada, ajuste, merma, devolución, transferencia | 5 | P1 | #39 | RN-INV-1 |
| RF-INV-05 | Stock mínimo y alertas | 5 | P1 | #39 | RN-INV-8 |
| RF-INV-06 | Conteo físico y ajustes con autorización | 5 | P1 | #39 | RN-INV-11 |
| RF-INV-07 | Transferencia entre almacenes y sucursales | 5 | P1 | (no diseñada) | RN-INV-13 |
| RF-INV-08 | Transferencias con líneas, cantidades enviadas y recibidas, diferencias y movimientos | 5 | P1 | (no diseñada) | RN-INV-13 |
| RF-COM-01 | Proveedores y su historial | 5 | P1 | #41 | — |
| RF-COM-02 | Órdenes de compra y recepciones parciales | 5 | P1 | #41, #42 | RN-COM |
| RF-COM-03 | Pagos a proveedores y deuda | 5 | P1 | #41 | RN-COM-5 |
| RF-GAS-01 | Gastos operativos con categorías, adjuntos y estados | 5 | P1 | #43 | RN-GAS |
| RF-REP-01 | Reportes de ventas por día, semana, mes, sucursal, empleado, servicio y método | 7 | P1 | #35 | — |
| RF-REP-02 | Productos más y menos vendidos, rentabilidad | 7 | P1 | #35, #44 | — |
| RF-REP-03 | Estado de resultados estimado | 7 | P1 | #44 | Estimación operativa |
| RF-REP-04 | Exportar a Excel y PDF | 7 | P1 | #44 | — |
| RF-REP-05 | Consolidado multi-sucursal | 7 | P1 | #35 | MATRIZ §3.7 |
| RF-REP-06 | Reporte básico de ventas diarias disponible desde el MVP | 4 | P0 | #35 | — |

## 8. Clientes y canales adicionales (fase 6, P2)

| ID | Requisito | Pantalla |
|---|---|---|
| RF-RES-01 | Reservas con disponibilidad y sin solapes | #45 |
| RF-RES-02 | Lista de espera y registro de llegada | #45 |
| RF-CRM-01 | Clientes con historial y consentimientos | #46 |
| RF-CRM-02 | Puntos, niveles y cupones configurables | #46 |
| RF-QR-01 | Menú digital con marca y disponibilidad | #48 |
| RF-QR-02 | Pedido por QR con personalización y envío | #49, #50 |
| RF-DEL-01 | Pedidos de delivery y para llevar con zonas, costo y repartidor propio | #47 |
| RF-DEL-02 | Integraciones con plataformas de terceros | **Futuro** |
| RF-RES-03 | Reserva pública web | (no diseñada) |

## 9. Integraciones futuras (no se implementan ahora)

| ID | Integración | Condición |
|---|---|---|
| RF-INT-01 | Facturación fiscal electrónica (Bolivia y otros países) | O-03 |
| RF-INT-02 | Pasarelas de pago y verificación bancaria | O-02 |
| RF-INT-03 | Mensajería (correo transaccional, WhatsApp oficial, SMS) | O-08 |
| RF-INT-04 | Plataformas de delivery de terceros | A-13 |
| RF-INT-05 | Conectores contables | A-13 |

## 10. Historias de usuario representativas

| Rol | Historia | Criterios |
|---|---|---|
| Superadmin | Como superadmin quiero registrar el pago de un restaurante y reactivar su servicio para que vuelva a operar sin perder datos | AC-SUB-05, AC-SUB-06 |
| Propietario | Como propietario quiero exportar mis ventas aunque mi suscripción esté vencida para no perder mi información | AC-SUB-04 |
| Administrador | Como administrador quiero crear roles con permisos limitados para controlar qué ve cada empleado | AC-RBAC-05, 06, 09 |
| Mesero | Como mesero quiero ver al instante qué mesas están libres para no abrir una mesa ocupada | AC-ORD-01 |
| Mesero | Como mesero quiero enviar la comanda aunque se caiga mi conexión para no perder el pedido ni duplicarlo | AC-ORD-02, AC-RT-04 |
| Cocina | Como cocinero quiero recibir solo los productos de mi estación y confirmar cambios y cancelaciones | AC-RT-09 |
| Cajero | Como cajero quiero dividir una cuenta entre varias personas y métodos sin que el total exceda el saldo | AC-CAJ-01, 08 |
| Cajero | Como cajero quiero cerrar mi caja y ver la diferencia | AC-CAJ-04 |
| Gerente | Como gerente quiero autorizar con mi PIN una anulación y que quede registrada | AC-RBAC-02 |
| Encargado de inventario | Como encargado quiero que una anulación tras preparar registre merma y no devuelva stock | AC-ORD-03 |
| Contador | Como contador quiero consultar ventas, gastos y cierres sin poder modificarlos | AC-RBAC-09 |
| Auditor | Como auditor quiero revisar la bitácora filtrada por usuario y acción | RN-AUD |

## 11. Requisitos no funcionales

| ID | Requisito | Medición | Documento |
|---|---|---|---|
| RNF-01 | Aislamiento total entre tenants | ISO-01…ISO-29 pasan | MODELO_MULTI_TENANT §11 |
| RNF-02 | Rendimiento: lecturas p95 < 300 ms; escrituras p95 < 500 ms | Pruebas de carga | ARQUITECTURA §14 |
| RNF-03 | Propagación de eventos p95 < 1 s | AC-RT-01 | TIEMPO_REAL §11 |
| RNF-04 | Disponibilidad objetivo interna 99,5 % (sin compromiso contractual) | Monitoreo | O-15 |
| RNF-05 | RPO ≤ 15 min; RTO ≤ 4 h | Prueba de restauración | ARQUITECTURA §14 |
| RNF-06 | Integridad: las operaciones críticas son idempotentes y concurrentes-seguras | Pruebas de concurrencia | ARQUITECTURA §7 |
| RNF-07 | Seguridad: SEG-01…SEG-10 | Pruebas de seguridad | SEGURIDAD §13 |
| RNF-08 | Usabilidad: objetivos táctiles ≥ 44 px, contraste AA, navegación por teclado en escritorio | Auditoría de accesibilidad | DESIGN.md |
| RNF-09 | Responsive y PWA: escritorio, tablet, móvil y pantalla de cocina | Pruebas E2E por dispositivo | ARQUITECTURA §5 |
| RNF-10 | Trazabilidad: toda operación crítica en `audit_log` con usuario y motivo | SEG-04 | SEGURIDAD §8 |
| RNF-11 | Mantenibilidad: límites de módulos verificados; cobertura mínima en servicios de dominio | CI | ARQUITECTURA §3 |
| RNF-12 | Observabilidad: logs con `request_id`, `tenant_id`; alertas | Revisión | ARQUITECTURA §13 |
| RNF-13 | Internacionalización: ninguna cadena fija en componentes | Lint | ARQUITECTURA §5 |
| RNF-14 | Documentación de la API OpenAPI vigente | CI | ARQUITECTURA §4 |
| RNF-15 | Conservación de datos: nada se elimina por vencimiento de suscripción | SEG-03 | RN-SUB-8 |
| RNF-16 | Integridad por clases de tabla (solo inserción, transición controlada, editable hasta finalizar) comprobada con SQL puro | Pruebas de integridad | MODELO_DATOS §16 |
| RNF-17 | Ningún rol de aplicación omite RLS; la plataforma no accede a tablas de negocio | ISO-16, ISO-22 | MODELO_MULTI_TENANT §4 |
| RNF-18 | Reanudación de eventos sin pérdidas aunque Redis falle | AC-RT-11, 12, 14 | TIEMPO_REAL §2.1, §6 |
