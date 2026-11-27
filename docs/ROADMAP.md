# Hoja de ruta de desarrollo

Fases basadas en el documento maestro, con dependencias corregidas y criterios de salida verificables. **No se asignan fechas**: dependen del equipo y de las decisiones abiertas. El tamaño (S, M, L, XL) es relativo y orientativo.

## 1. Ruta crítica, hitos y dependencias

```mermaid
flowchart LR
  F0[Fase 0<br/>Fundamentos] --> F1[Fase 1<br/>Núcleo SaaS]
  F1 --> F2[Fase 2<br/>Administración]
  F2 --> F3[Fase 3<br/>Sala y cocina]
  F3 --> F4[Fase 4<br/>Caja y pagos]
  F4 --> H1{{H1 MVP funcional}}
  H1 --> F8A[Fase 8A<br/>Endurecimiento]
  F8A --> H2{{H2 Prueba interna}}
  H2 --> H3{{H3 Piloto controlado}}
  H3 --> F5[Fase 5<br/>Inventario]
  H3 --> F6[Fase 6<br/>Clientes y canales]
  F5 --> F7[Fase 7<br/>Reportes]
  F5 --> F8B[Fase 8B<br/>Pre-lanzamiento]
  F6 --> F8B
  F7 --> F8B
  F8B --> H4{{H4 Lanzamiento comercial}}
```

Cuatro hitos **distintos** (P-28). No se mezclan:

| Hito | Qué significa | Quién lo usa | Datos |
|---|---|---|---|
| **H1 MVP funcional** | Las fases 1–4 cumplen sus requisitos P0 y criterios de aceptación en un entorno de pruebas | Equipo de desarrollo y QA | Datos de prueba |
| **H2 Prueba interna** | Entorno parecido a producción y fase 8A completa; el equipo opera restaurantes simulados de principio a fin | Equipo propio | Datos simulados |
| **H3 Piloto controlado** | 1 a 3 restaurantes reales usan **solo el alcance del MVP**, con acuerdo escrito, soporte y plan de retroceso | Restaurantes piloto | Datos reales de los pilotos |
| **H4 Lanzamiento comercial** | Venta abierta a nuevos restaurantes con planes, precios, soporte y condiciones definidos | Mercado | Datos reales |

Detalle, entrada y salida de cada hito en el §14.

Cambios respecto del documento maestro y de la versión anterior de este roadmap:

| Cambio | Razón |
|---|---|
| El outbox, la secuencia por flujo y la clasificación de operaciones por suscripción se construyen en la **fase 1**, no en la 3 | Todo lo operativo depende de ellos |
| El **motor de autorizaciones** (aprobaciones con PIN, pantalla #33) pasa a la **fase 3**; la fase 4 solo añade las aprobaciones financieras | Anular ítems enviados a cocina (fase 3) ya exige autorización |
| El CRUD de **estaciones de cocina** pasa a la fase 2 | El producto del menú referencia su estación |
| La **impresión mínima por navegador** de comandas y comprobantes entra en la fase 3; la configuración completa de impresoras (#38) queda en la fase 4 | Los tickets de una estación sin pantalla la necesitan |
| La fase 8 se divide en **8A** (antes de la prueba interna y el piloto) y **8B** (antes del lanzamiento) | El piloto no puede esperar a la fase 8 completa, pero tampoco puede ocurrir sin seguridad, respaldos y monitoreo |
| El piloto ocurre **después** de H2, no al final de la fase 4 | Un MVP funcional no es lo mismo que uno endurecido |
| Las fases 5, 6 y 7 se hacen **después** del piloto, con su retroalimentación | Reduce riesgo y evita construir módulos que el piloto no usa |
| Las pruebas de aislamiento, de integridad por clases y de concurrencia empiezan en la fase 0/1 | Son el riesgo más caro de corregir tarde |

## 2. Fase 0 — Fundamentos y preparación (L)

**Objetivo**: dejar listos los cimientos técnicos y de diseño.

| Entregable | Detalle |
|---|---|
| Repositorio y estructura | Monorepo: `backend/`, `frontend/`, `docs/`, `design/` (los HTML de Stitch como referencia) |
| Backend base | Proyecto Django, apps vacías, configuración por entorno, dos alias de base de datos, `import-linter`, `drf-spectacular` |
| Base de datos | Roles `restoos_owner/app/platform`, `TenantModel`, utilidades `set_config`, plantilla de migración con RLS, función `tenant_default()` |
| Infraestructura local | Docker Compose: Postgres, Redis, web, ws, worker, beat. **PgBouncer se añade después** de validar Django + RLS sin pooler (ARQUITECTURA §12) |
| Frontend base | Vite + React + TS + Tailwind con tokens de `DESIGN.md`; shells de restaurante, superadmin y público; i18n; cliente OpenAPI; PWA mínima |
| Biblioteca de componentes | Shell, menú agrupado, StatCard, StatusChip, DataTable, PinPad, ApprovalDialog, ConnectivityBanner |
| Calidad | CI con lint, pruebas, esquema OpenAPI, ISO-01 y `import-linter` |
| Decisiones | P-01…P-31 aprobadas (2026-11-22); P-32 pendiente; O-01 solo para producción (la fase 0 usa contenedores locales) |

> **Estado (2026-11-22): técnicamente completa en local; cierre pendiente del CI en GitHub y de la revisión.** Evidencia y pendientes en [FASE_0_RESULTADOS.md](FASE_0_RESULTADOS.md). La infraestructura transversal de la fase 1 (auditoría, outbox, idempotencia) ya existe y está probada; identidad, planes y aprovisionamiento no han empezado.

**Criterio de salida**: una petición de ejemplo pasa por middleware, `set_config`, RLS y devuelve datos de un solo tenant; ISO-01…ISO-05 pasan; el frontend carga el shell con datos de prueba.

## 3. Fase 1 — Núcleo SaaS (L)

| Bloque | Contenido | Pantallas |
|---|---|---|
| Identidad | `platform_users`, `identities` (solo credenciales), `memberships`, `employee_profiles`, sesiones, 2FA, recuperación, PIN con política única (SEGURIDAD §2.3), terminales | #12 |
| Aprovisionamiento | `provisioning_jobs`, función `provisioning.seed_tenant`, invitaciones, barrido de recuperación (FLUJOS F1); roles de base de datos y puentes (MODELO_MULTI_TENANT §4) | #3 |
| Operaciones por suscripción | Clasificación `read/export/settle/admin/create` en cada endpoint y corte controlado (RN-SUB-5/6) | — |
| Plataforma | Tenants, planes, módulos, límites, suscripciones, política de vencimiento | #2, #3, #4 |
| Cobranza manual | Reporte y verificación de pagos, extensión de gracia, estados RN-SUB, tarea de evaluación | #5 |
| Portal restringido | Pantalla de acceso restringido y reporte de pago | #6, #8, #9 (con #7 y #10 como variantes) |
| Transversales | `audit_log`, `outbox_events`, `idempotency_keys`, notificaciones internas, canal `tenant`, exportación de datos | — |
| Aislamiento | Suite ISO-01…ISO-29 completa | — |
| Sesión de soporte | Solo si se aprueba O-11 | — |

> **Estado (2026-11-27): técnicamente completa con excepciones declaradas; cierre pendiente del CI en GitHub y de tu aprobación.** Revisión criterio por criterio en [FASE_1_CIERRE.md](FASE_1_CIERRE.md).

**Dependencias**: fase 0. **Criterios de salida**: AC-F1; AC-SUB-01…08; ISO-01…29; AC-RBAC-07/08 (módulos); el superadmin crea un tenant y el administrador entra.

## 4. Fase 2 — Administración del restaurante (L)

| Bloque | Contenido | Pantallas |
|---|---|---|
| Configuración | Negocio, sucursales, horarios, métodos de pago, parámetros | #13, #14 |
| Usuarios y roles | 13 roles base, roles personalizados, permisos especiales, asignación por sucursal, dispositivos | #15 |
| Menú | Categorías, productos, variantes, modificadores, disponibilidad, precios por canal | #17 |
| Estaciones de cocina | CRUD de `kitchen_stations` y tiempos objetivo (se asignan a productos) | #17 |
| Catálogo de permisos | `permissions.yml`, generación de roles base, pruebas rol × endpoint y menú (P-30) | #15 |
| Mi suscripción | Consulta de plan, uso y pagos | #11 |
| Auditoría | Pantalla de bitácora | #16 |
| Perfil | Idioma y 2FA del usuario (pantalla por diseñar) | — |

**Dependencias**: fase 1. **Salida**: AC-RBAC-01…09; un tenant nuevo completa el asistente (AC-F3) y publica un menú.

## 5. Fase 3 — Operación en sala y cocina (XL)

| Bloque | Contenido | Pantallas |
|---|---|---|
| Salón | Editor de mesas y mapa en vivo | #18, #19, #20 |
| Pedidos | Sesiones de mesa, rondas, modificadores, estados separados, historial | #21, #22, #23, #27 |
| Cocina | Tickets por estación, estados por ítem, alertas, modo quiosco | #25, #26 |
| Tiempo real | Consumers, grupos, cursor de reanudación, `ack` crítico, banner de conexión | #34 |
| Notificaciones | Avisos al mesero, sonoros, centro de notificaciones | #37 |
| Turnos | Mi turno | #24 |
| Autorizaciones | Motor de aprobaciones (`approvals`), PIN de supervisor, aprobación remota, anulación de ítems por etapa, pantalla de cola | #33 |
| Impresión mínima | Comanda y comprobante por navegador (sin configuración avanzada) | — |
| Offline limitado | Cola de comandas idempotente | #34 |

**Dependencias**: fase 2 (menú y roles). **Salida**: AC-ORD-01, 02, 05, 06, 07; AC-RT-01…AC-RT-10; pruebas concurrentes de RN-MES-1 y RN-MES-3; E2E "mesero → cocina → mesero".

## 6. Fase 4 — Caja y pagos (XL)

| Bloque | Contenido | Pantallas |
|---|---|---|
| POS | Cuentas abiertas, cobros, división, propinas, descuentos | #28, #29, #30 |
| Caja | Apertura, movimientos, cierre, X/Z | #31, #32 |
| Autorizaciones financieras | Se amplía el motor de la fase 3: descuentos sobre tope, cortesías, reembolsos por método, anulación de pagos, diferencia de caja | #33 |
| Comprobantes internos | Numeración, impresión o PDF, copias | — |
| Impresión | Rutas y trabajos (navegador primero; agente local si se aprueba) | #38 |
| Reporte básico de ventas | Ventas del día y por método | #35 (versión mínima) |
| Auditoría financiera | Verificar que cada operación crítica queda registrada | #16 |

**Dependencias**: fase 3. **Salida**: AC-CAJ-01…08; AC-RBAC-02/03; pruebas de concurrencia de pago doble y cierre con pagos en vuelo; conciliación de caja de un día completo en un entorno de prueba.

### Hito H1: **MVP funcional** (fin de la fase 4)

El producto permite, **en un entorno de pruebas**, operar un día completo: abrir caja, tomar pedidos, cocinar, cobrar, cerrar caja y consultar el cierre, con roles, auditoría y suscripción. **No** es un producto listo para clientes: faltan la fase 8A, la prueba interna y el piloto.

## 7. Fase 5 — Inventario y abastecimiento (L)

Dependencias: fases 2 y 4. Contenido: almacenes, ingredientes, unidades y conversiones, recetas versionadas, consumo por evento, mermas, ajustes, transferencias, compras, recepciones, proveedores, gastos. Pantallas: #39–#43 más transferencias (por diseñar).
**Salida**: AC-ORD-03/04 con inventario activo; pruebas de conversión de unidades; recepción parcial; conteo con ajuste autorizado.

## 8. Fase 6 — Clientes y canales (L)

Dependencias: fases 3 y 4. Contenido: reservas y espera, clientes y fidelización, menú QR con pedidos, delivery y para llevar (repartidores propios). Pantallas: #45–#50. No hay integraciones de terceros.
**Salida**: AC de reservas (E-21…E-25), pedido QR (ISO-14), delivery propio.

## 9. Fase 7 — Reportes y analítica (M)

Dependencias: fases 4 y 5. Dashboards, P&L estimado, rentabilidad, consolidado, exportaciones. Pantallas: #35, #36, #44, MRR/ARR superadmin. Réplica de lectura si hace falta.

## 10. Fase 8 — Preparación para producción (dividida)

### Fase 8A — Endurecimiento previo a la prueba interna y al piloto (M)

Requiere: fases 1–4 (H1). **Debe terminar antes de H2.**

| Área | Entregables |
|---|---|
| Seguridad | Revisión formal de seguridad; DAST; revisión de CSP; revisión de funciones `SECURITY DEFINER`; simulacro de incidente; procedimiento de `restoos_breakglass` (O-23) |
| Rendimiento | Pruebas de carga con el perfil de ARQUITECTURA §14, incluida la contención del contador de eventos |
| Despliegue | Entorno de producción (tras O-01), CI/CD, migraciones sin tiempo caído |
| Datos | Respaldos y **prueba de restauración** realizada; política de retención mínima (O-04) para el piloto |
| Monitoreo | Métricas, alertas y tablero de salud; conciliación nocturna de invariantes activa |
| Correo | Proveedor de correo transaccional (invitaciones, recuperación, avisos) decidido (O-08) |
| Documentación y capacitación | Manuales por rol del alcance del MVP |
| Plan de retroceso | Cómo volver el piloto a su método anterior y exportar sus datos |

### Fase 8B — Pre-lanzamiento (M)

Requiere: H3 y las fases del alcance comercial (5, 6 y 7 según se decidan). **Debe terminar antes de H4.**

| Área | Entregables |
|---|---|
| Comercial | Precios, planes y add-ons (O-06); marca (O-07); compromisos de disponibilidad (O-15) |
| Soporte | Tickets y procedimientos (fase 8 de plataforma), canal de soporte |
| Legal y datos | Política de retención y de borrado (O-04), términos de servicio, tratamiento de datos personales |
| Operación de cobranza | Proceso manual estable; evaluación de pasarela (O-02) según volumen |
| Capacitación | Materiales para nuevos restaurantes y servicio de implementación |
| Calidad | Regresión completa, accesibilidad, revisión de seguridad final |

## 11. Plan de pruebas por fase

| Fase | Pruebas obligatorias |
|---|---|
| 0 | ISO-01…05; pruebas de middleware y `set_config`; `import-linter`; ISO-16, ISO-20 y ISO-22 apenas existan los roles |
| 1 | ISO-01…29; ciclo de vida de suscripción (AC-SUB-*); permisos de plataforma; PIN y sesión; aprovisionamiento idempotente y recuperable (AC-F1b, AC-F1c); outbox sin huecos (AC-RT-11, 14, 15); clasificación de operaciones (AC-SUB-09…11) |
| 2 | Matriz rol × endpoint generada (AC-RBAC-09); validación de límites de plan |
| 3 | Concurrencia de mesa y pedido; idempotencia de envío; tiempo real AC-RT-*; reanudación por cursor con Redis caído (AC-RT-12); comandas encoladas (AC-ORD-10, 11); motor de autorizaciones (AC-RBAC-02, 03, 10, 11); integridad de clases A/B/C; E2E en móvil y pantalla de cocina |
| 4 | Pago doble, división exacta, cierre con pagos en vuelo, fórmulas de caja (AC-CAJ-09…12), reembolsos por método, cierre de pedido (AC-ORD-08); PDF y numeración sin saltos |
| 5 | Conversión de unidades; consumo, reversa y merma; recepción parcial; transferencias |
| 6 | Solapes de reserva; token QR; ruta de delivery |
| 7 | Reportes contra datos conocidos; ningún cruce de tenants en exportaciones |
| 8A | Revisión de seguridad, carga, restauración de respaldo, simulacro de incidente |
| 8B | Regresión completa, accesibilidad, seguridad final, flujo de cobranza manual de punta a punta |

Reglas permanentes: toda tabla nueva trae su prueba de RLS; todo endpoint nuevo entra en la prueba generada de permisos; toda operación crítica nueva trae prueba de idempotencia y de concurrencia.

## 12. Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Política RLS mal escrita | Fuga de datos | ISO en CI, revisión de cada migración, `FORCE RLS` |
| Alcance excesivo | Retraso | MVP al final de la fase 4; fases 6 y 7 recortables |
| Concurrencia mal resuelta en caja y mesas | Pérdidas económicas | Restricciones en BD y pruebas de carga concurrente desde la fase 3 |
| Diseños inconsistentes con las decisiones | Retrabajo | Normalización hecha; revisión de cada pantalla antes de implementarla (INVENTARIO) |
| Tiempo real inestable en redes de restaurante | Mala experiencia | Respaldo por consulta periódica; cola de comandas; indicador de conexión |
| Impresión sin soporte universal | Fricción | Opción de pantalla/PDF; agente local opcional (O-09) |
| Decisiones abiertas sin cerrar | Bloqueos | Tabla de DECISIONES_TECNICAS §3 con fase que bloquea cada una |
| Integración fiscal exigida por el piloto | Rechazo comercial | Aclarar A-06 con cada piloto; puerto preparado (ARQUITECTURA §10) |
| Cobranza manual escala mal | Operación del superadmin | Vista de cartera (#5), recordatorios; evaluar pasarela (O-02) cuando el volumen lo justifique |

## 13. Decisiones que bloquean fases

| Decisión | Bloquea |
|---|---|
| P-01…P-31 (aprobación) | Fase 0 |
| O-01 (hosting) | Fase 0 (entorno de pruebas) y fase 8A (producción) |
| O-11 (soporte) | Fase 1 |
| O-12 (alcance offline) | Fase 3 |
| O-10 (topes y propina) | Fase 4 |
| O-09 (impresión) | Fase 4 |
| O-05 (stock negativo) | Fase 5 |
| O-06 (precios) | Lanzamiento comercial |
| O-04 (retención) | Fase 8A (mínimo para el piloto) y 8B (política final) |
| O-08 (correo) | Fase 8A (proveedor) |
| O-19, O-21 (autoaprobación, cola offline) | Fase 3 |
| O-23 (`restoos_breakglass`) | Fase 8A |

## 14. Hitos: entrada y salida

| Hito | Requisitos de entrada | Criterios de salida | Fuera de alcance |
|---|---|---|---|
| **H1 MVP funcional** | Fases 0–4 implementadas; decisiones P-01…P-31 aprobadas | Todos los requisitos P0; AC-SUB, AC-ORD, AC-CAJ, AC-RBAC, AC-RT y ISO-01…29 pasan en CI; E2E de los 13 flujos del MVP (F1–F8, F13) | Producción real, clientes, módulos de las fases 5–7 |
| **Fase 8A** | H1 | Revisión de seguridad sin hallazgos críticos abiertos; carga cumple ARQUITECTURA §14; restauración probada; monitoreo activo | — |
| **H2 Prueba interna** | Fase 8A; entorno parecido a producción | El equipo opera restaurantes simulados con todos los roles y dispositivos durante servicios completos; cierres de caja conciliados; cero pérdida de eventos; cero duplicados; defectos bloqueantes cerrados | Datos reales de terceros |
| **H3 Piloto controlado** | H2; acuerdo con 1–3 restaurantes (alcance MVP, facturación fiscal por su cuenta, soporte, plan de retroceso); O-01, O-08 y retención mínima resueltos | Los pilotos operan sin incidentes graves de datos ni de dinero; indicadores de uso; lista de mejoras priorizada | Módulos de inventario, reservas, QR, delivery y CRM; cobro automático |
| **Fases 5–7** | H3 (o en paralelo según la retroalimentación) | Cada una cumple sus criterios de salida | — |
| **Fase 8B** | Fases del alcance comercial | Ver §10 | — |
| **H4 Lanzamiento comercial** | Fase 8B; O-06, O-07, O-15, O-04 | Planes y precios publicados, soporte operativo, proceso de cobranza manual estable, términos y política de datos aprobados | — |

## 15. Verificación de dependencias entre fases

Se revisó cada fase contra lo que requiere. Dependencias hacia adelante encontradas y corregidas:

| # | Dependencia hacia adelante | Corrección |
|---|---|---|
| 1 | Anular ítems enviados (fase 3) requiere autorizaciones y PIN (estaban en la fase 4) | Motor de autorizaciones en la fase 3 |
| 2 | El producto del menú (fase 2) referencia estaciones de cocina (fase 3) | CRUD de estaciones en la fase 2 |
| 3 | Estación sin pantalla (fase 3) necesita impresión (fase 4) | Impresión mínima por navegador en la fase 3 |
| 4 | Invitaciones y recuperación de contraseña (fase 1) necesitan correo (decisión O-08) | Correo de consola en desarrollo; proveedor requerido antes del piloto (8A) |
| 5 | Comandas encoladas (fase 3) necesitan precios con vigencia (fase 2) y claves de idempotencia (fase 1) | Reglas de precio con vigencia en la fase 2; idempotencia en la fase 1 |
| 6 | El reporte básico (fase 4) usa el dashboard (#35, P1) | Versión mínima de ventas del día en la fase 4 |
| 7 | Gastos pagados desde caja (fase 5) requieren caja (fase 4) | Orden mantenido: fase 5 después de la 4 |
| 8 | El outbox y el contador por flujo (fase 3 antes) | Pasan a la fase 1 |
| 9 | Costos y rentabilidad (fase 7) requieren recetas (fase 5) | La fase 7 depende de la 5, no solo de la 4 |
| 10 | El piloto dependía de la fase 8 completa | Fase 8A previa al piloto |

Matriz resultante (cada fase solo requiere fases anteriores):

| Fase | Requiere |
|---|---|
| 0 | Decisiones P-01…P-31 |
| 1 | 0 |
| 2 | 1 |
| 3 | 1, 2 |
| 4 | 1, 2, 3 |
| 8A | 1–4 |
| 5 | 2, 4 (y 8A/H3 por orden de entrega) |
| 6 | 2, 3, 4 |
| 7 | 4, 5 |
| 8B | 5–7 según alcance |
