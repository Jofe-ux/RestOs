# Resumen ejecutivo

## 1. Qué es RestoOS

RestoOS (nombre provisional) es una plataforma SaaS multi-restaurante para gestionar toda la operación gastronómica en tiempo real: salón, pedidos, cocina, caja, inventario, compras, reservas y reportes. El propietario del SaaS administra planes, módulos, límites y cobranza desde una consola central; cada restaurante trabaja en un espacio propio, aislado y configurable.

Mercado inicial: Bolivia. Moneda predeterminada BOB y zona horaria `America/La_Paz`, ambas configurables por restaurante.

## 2. Estado actual

| Área | Estado |
|---|---|
| Negocio y alcance | Definidos y aprobados (A-01…A-15) |
| Diseño de interfaces | 50 pantallas en HTML (Stitch) normalizadas y clasificadas; no son código de producto |
| Documentación | 14 documentos maestros, inventario, normalización, control de calidad y auditoría técnica profunda |
| Código | **No existe**. Ni backend ni frontend |
| Decisiones | 15 aprobadas (A), 31 propuestas aprobadas el 2026-11-22 (P-01…P-31), 1 propuesta nueva (P-32) y 23 abiertas (DECISIONES_TECNICAS §3) |

## 3. Decisiones clave aprobadas

- **Datos**: PostgreSQL compartido con `tenant_id` y Row-Level Security; aislamiento en base de datos y en backend con pruebas específicas.
- **Stack**: React + Vite + TypeScript + Tailwind; Python + Django + DRF; PostgreSQL; Redis; Django Channels; Celery; PWA. Monolito modular.
- **Fiscalidad**: solo comprobantes internos en el MVP; la integración fiscal es futura y la arquitectura la deja preparada.
- **Cobranza**: pagos de suscripción registrados manualmente por el superadmin; sin pasarela.
- **Suscripciones**: 7 días de gracia por defecto y configurables; modo restringido (lectura, exportación, cierre de caja, resolución de órdenes abiertas); nunca se pierde información.
- **Planes**: Básico, Profesional y Empresarial; módulos, límites y precios configurables. No hay precios definidos.
- **Estructura**: tenant → sucursales; usuarios con permisos por una o varias sucursales.
- **Dispositivos**: web responsive y PWA para PC, tablet, móvil y pantallas de cocina.

## 4. Qué se construirá primero

```mermaid
flowchart LR
  A[Fase 0<br/>Fundamentos] --> B[Fase 1<br/>Núcleo SaaS]
  B --> C[Fase 2<br/>Administración]
  C --> D[Fase 3<br/>Sala y cocina]
  D --> E[Fase 4<br/>Caja y pagos]
  E --> H1{{H1 MVP funcional}}
  H1 --> F8A[Fase 8A<br/>Endurecimiento]
  F8A --> H2{{H2 Prueba interna}}
  H2 --> H3{{H3 Piloto controlado}}
  H3 --> F[Fases 5, 6 y 7]
  F --> F8B[Fase 8B]
  F8B --> H4{{H4 Lanzamiento comercial}}
```

Cuatro hitos separados: **H1 MVP funcional** (fin de la fase 4, entorno de pruebas), **H2 prueba interna** (el equipo opera restaurantes simulados), **H3 piloto controlado** (1 a 3 restaurantes reales con alcance MVP) y **H4 lanzamiento comercial**. 27 de las 50 pantallas pertenecen al MVP.

## 5. Qué hace distinto a esta especificación

1. **Estados separados**: pedido, pago, preparación, mesa y caja son máquinas de estado independientes; evita inconsistencias.
2. **Dinero e inventario sin edición**: los registros financieros, de stock y de auditoría se corrigen con registros compensatorios, nunca se editan ni borran.
3. **Idempotencia y concurrencia** como requisitos de diseño: dos meseros no abren la misma mesa, un cobro no se duplica, un envío a cocina no se repite.
4. **Aislamiento verificable**: 29 pruebas de aislamiento bloquean cada despliegue.
5. **Operación continua ante un vencimiento**: nunca se corta una caja abierta ni se pierde una orden.

## 6. Riesgos principales

| Riesgo | Mitigación |
|---|---|
| Fuga entre tenants por RLS mal definida | `FORCE RLS`, roles de BD separados, ISO-01…29 en CI |
| Alcance amplio | MVP al final de la fase 4; fases 6 y 7 recortables |
| Concurrencia en mesas, caja y stock | Restricciones únicas, bloqueos y pruebas concurrentes |
| Impresión y red de restaurante | PWA con cola idempotente, PDF y navegador como alternativa |
| Cobranza manual | Vista de cartera, avisos, extensión de gracia; evaluar pasarela más adelante |
| Expectativa fiscal del piloto | Aclarar que el comprobante es interno y que cada restaurante mantiene su facturación |

## 7. Decisiones

**Aprobadas el 2026-11-22**: P-01 a P-31 como base arquitectónica, con restricciones vinculantes (sin `BYPASSRLS` en roles de aplicación, plataforma sin acceso a tablas de negocio, soporte desactivado hasta O-11, autoaprobación desactivada, idempotencia obligatoria en dinero, cola offline acotada, pruebas de aislamiento obligatorias, monolito modular, PgBouncer validado después de Django + RLS directos) y M-8, M-9 y M-10.

**Por aprobar**: P-32 (producto → estación por sucursal) y la redacción final de los ajustes A–F.

**Abiertas que no bloquean la fase 0**: O-01 (hosting, para producción), O-02 a O-23 según DECISIONES_TECNICAS §3. Bloquean fases posteriores: O-11 (fase 1), O-12 y O-21 (fase 3), O-09 y O-10 (fase 4), O-05 (fase 5), O-04 (fase 8A), O-06, O-07 y O-15 (lanzamiento comercial).

## 8. Dónde leer más

Ver [README.md](README.md) para el índice y el orden de lectura sugerido.
