# Modelo de negocio SaaS

Producto: **RestoOS** (nombre provisional, A-15). Plataforma multi-restaurante para gestión integral de operaciones gastronómicas. Mercado inicial: Bolivia (A-04).

## 1. Actores

```mermaid
flowchart TB
  SA[Superadmin de plataforma<br/>propietario del SaaS y usuarios globales autorizados]
  subgraph T[Tenant = restaurante o negocio gastronómico]
    OW[Propietario / Administrador]
    S1[Sucursal 1]
    S2[Sucursal N]
    EMP[Empleados con roles y permisos]
  end
  CL[Clientes finales<br/>menú QR, reservas, delivery]
  SA -- planes, módulos, límites, cobranza --> T
  OW --> S1
  OW --> S2
  EMP --> S1
  EMP --> S2
  CL -. canal público .-> S1
```

| Actor | Descripción | Qué controla |
|---|---|---|
| Superadmin | Identidad de plataforma, separada de cualquier empleado de restaurante | Tenants, planes, módulos, límites, suscripciones, pagos de suscripción, soporte, auditoría de plataforma |
| Propietario / Administrador del tenant | Responsable del negocio | Sucursales, usuarios, roles, menú, mesas, inventario, caja, reportes del propio tenant |
| Personal | Mesero, cocina, cajero, etc. | Solo lo que sus roles permiten, en sus sucursales |
| Cliente final | Persona que escanea un QR, reserva o pide delivery | Su pedido o reserva; nunca ve datos de otros clientes |

Un restaurante **nunca** consulta ni modifica información de otro (A-01). El superadmin tampoco entra a los datos operativos de un tenant salvo mediante la sesión de soporte auditada (O-11).

## 2. Propuesta de valor

1. Un solo flujo conecta sala, cocina, caja, inventario y compras en tiempo real.
2. Cada restaurante activa solo los módulos de su plan.
3. Operación en tablets, móviles y pantallas de cocina sin instalar nada (PWA).
4. Control y trazabilidad: anulaciones, descuentos y cierres de caja quedan registrados.

## 3. Estructura comercial

El superadmin define el catálogo. Todo valor es **dato configurable** (A-12); nada se codifica en la lógica de negocio.

### 3.1 Qué define un plan

| Atributo | Ejemplo de tipo | Observación |
|---|---|---|
| Nombre | Texto | Iniciales: Básico, Profesional, Empresarial |
| Módulos incluidos | Lista de códigos de módulo | Ver §4 |
| Límites | `max_branches`, `max_users`, `max_pos_terminals`, `max_kds_screens`, `storage_mb`, `qr_orders_per_month` | `NULL` = sin límite |
| Ciclos de cobro | Mensual, anual | Descuento anual configurable |
| Precio | Importe + moneda de cobro | **Por definir** (O-06) |
| Prueba gratuita | Días (0 = sin prueba) | O-13 |
| Add-ons permitidos | Módulos o cantidades adicionales | Precio por add-on configurable |

### 3.2 Distribución inicial de módulos (propuesta de referencia, no definitiva)

| Módulo | Básico | Profesional | Empresarial |
|---|---|---|---|
| Núcleo (acceso, roles, sucursal, auditoría) | ✔ | ✔ | ✔ |
| Mesas y salón | ✔ | ✔ | ✔ |
| Menú y productos | ✔ | ✔ | ✔ |
| Pedidos y mesero | ✔ | ✔ | ✔ |
| Cocina (KDS) | ✔ | ✔ | ✔ |
| POS y caja | ✔ | ✔ | ✔ |
| Inventario y recetas | — | ✔ | ✔ |
| Compras y proveedores | — | ✔ | ✔ |
| Gastos | — | ✔ | ✔ |
| Reservas | — | ✔ | ✔ |
| Reportes avanzados | — | ✔ | ✔ |
| Clientes y fidelización | add-on | add-on | ✔ |
| Menú QR con pedidos | add-on | add-on | ✔ |
| Delivery y para llevar | add-on | add-on | ✔ |
| Multi-sucursal y reportes consolidados | 1 sucursal | hasta N | ✔ |

Las cantidades (N) y qué módulos van en qué plan se deciden en O-06. Este cuadro solo sirve para dimensionar el desarrollo por fases.

### 3.3 Modelos de cobro evaluados

| Modelo | Ventaja | Riesgo | Recomendación |
|---|---|---|---|
| Suscripción mensual | Entrada fácil; flujo de caja constante | Más mora | Disponible |
| Suscripción anual | Menos rotación; descuento | Pago inicial grande | Disponible, descuento configurable |
| Planes escalonados | Claridad | Rigidez | **Base** |
| Cobro por sucursal adicional | Escala con el negocio | Complejidad de facturación | Como add-on |
| Add-ons por módulo | Ingresos extra | Fragmenta el producto | Solo módulos grandes (QR, delivery, CRM) |
| Implementación y capacitación | Cubre costo de arranque | Esfuerzo humano | Servicio único, fuera del sistema |

Los pagos de suscripción se **registran manualmente** (A-05). No hay cobro automático ni débito recurrente; cada pago es un registro verificado por una persona.

## 4. Catálogo de módulos

Cada módulo es una app del monolito (ARQUITECTURA §3) y un código en la tabla `modules`.

| Código | Módulo | Pantallas | Depende de |
|---|---|---|---|
| `core` | Acceso, roles, sucursales, configuración, auditoría | #12–16 | — (siempre activo) |
| `floor` | Mesas y salón | #18–21 | core |
| `menu` | Menú y productos | #17 | core |
| `orders` | Pedidos y mesero | #22, #23, #27 | floor, menu |
| `kds` | Cocina | #25, #26 | orders |
| `pos` | POS y caja | #28–33 | orders |
| `inventory` | Inventario y recetas | #39, #40 | menu |
| `purchasing` | Compras y proveedores | #41, #42 | inventory |
| `expenses` | Gastos | #43 | core (pos opcional: gastos pagados desde caja) |
| `reservations` | Reservas y espera | #45 | floor |
| `crm` | Clientes y fidelización | #46 | core |
| `qr_menu` | Menú QR con pedidos | #48–50 | orders, floor |
| `delivery` | Delivery y para llevar | #47 | orders |
| `reports` | Reportes avanzados y financieros | #35, #36, #44 | pos, expenses (inventory opcional para costos) |

La numeración remite a [INVENTARIO_PANTALLAS.md](INVENTARIO_PANTALLAS.md). Reglas de activación: RN-MOD-1 a RN-MOD-4 en REGLAS_NEGOCIO.

## 5. Ciclo de vida de una suscripción

```mermaid
stateDiagram-v2
  [*] --> trialing: alta con prueba
  [*] --> active: alta sin prueba
  trialing --> active: primer pago registrado
  trialing --> expired_trial: fin de prueba sin pago
  active --> grace: llega el vencimiento sin pago
  grace --> active: pago verificado
  grace --> restricted: pasan los días de gracia
  restricted --> active: pago verificado
  restricted --> suspended: decisión del superadmin
  suspended --> active: reactivación
  active --> cancelled: cancelación pedida
  restricted --> cancelled: cancelación pedida
  suspended --> cancelled: cancelación pedida
  expired_trial --> active: pago verificado
  cancelled --> [*]
```

| Estado | Ventas y comandas nuevas | Consultar y exportar | Cerrar caja y resolver órdenes abiertas | Quién llega aquí |
|---|---|---|---|---|
| `trialing` / `active` | Sí | Sí | Sí | Alta, pago |
| `grace` | Sí (con aviso visible) | Sí | Sí | Vence sin pago |
| `restricted` | **No** | Sí | **Sí** | Fin de gracia |
| `suspended` | No | Solo propietario | Solo cierre de lo pendiente | Superadmin |
| `cancelled` | No | Solo propietario (periodo de exportación) | — | Cancelación |

Nunca se elimina información por vencimiento (A-08). Detalles en REGLAS_NEGOCIO RN-SUB.

## 6. Cobranza manual

```mermaid
sequenceDiagram
  participant R as Restaurante (propietario)
  participant S as Sistema
  participant A as Superadmin
  S->>R: Avisos previos al vencimiento (días configurables)
  R->>S: Reporta pago (monto, fecha, N° operación, comprobante)
  S->>A: Cola de pagos por verificar
  A->>A: Contrasta con el extracto bancario
  A->>S: Registra pago verificado y periodo cubierto
  S->>S: Extiende vigencia y reactiva si estaba restringido
  S->>R: Notificación de pago confirmado
```

El superadmin también puede registrar un pago sin reporte previo. Cada registro guarda: usuario, fecha, monto, moneda de cobro, método, referencia, comprobante adjunto y periodo cubierto. Un pago puede **anularse** con motivo, nunca borrarse.

## 7. Moneda y tipo de cambio

- El restaurante opera en su moneda (por defecto BOB).
- La suscripción se cobra en `billing_currency` (BOB o USD, u otra), independiente.
- Cuando difieren, el sistema muestra una **equivalencia referencial** con un tipo de cambio configurable por el superadmin. El tipo de cambio utilizado en un pago se guarda en el registro del pago.
- Los reportes del tenant nunca mezclan monedas.

## 8. Métricas de plataforma

| Métrica | Definición | Fuente |
|---|---|---|
| MRR | Suma de tarifas mensualizadas de suscripciones activas, en una moneda de reporte | `subscriptions` |
| ARR | MRR × 12 | derivada |
| Mora | Suscripciones en `grace`, `restricted` o `suspended` | `subscriptions` |
| Retención | Tenants activos al final / al inicio del periodo | `subscriptions` |
| Uso | Pedidos, usuarios, terminales por tenant | agregados de uso |

MRR y ARR dependen de que las tarifas estén cargadas; no existen cifras reales hasta que el superadmin las configure (O-06).

## 9. Fuera de alcance de la primera versión

Pasarelas y cobro automático, facturación fiscal, integraciones de delivery de terceros, WhatsApp oficial, aplicación nativa, múltiples marcas dentro de un tenant, IA y OCR (O-16).

## 10. Riesgos comerciales

| Riesgo | Mitigación |
|---|---|
| Mora por cobro manual | Avisos configurables, periodo de gracia, vista de cobranza (#5) |
| Cliente piloto exige facturación fiscal integrada | Mantiene su facturador; el comprobante interno lo indica claramente (A-06) |
| Expectativa de funcionamiento 100 % sin conexión | Alcance explícito en O-12 |
| Alcance amplio | Roadmap por fases y por hitos: MVP funcional (H1) tras la fase 4, prueba interna (H2), piloto (H3) y lanzamiento comercial (H4) |
| Precios sin definir bloquean la venta | O-06 antes del lanzamiento comercial (H4); el piloto (H3) puede operar sin precios |
