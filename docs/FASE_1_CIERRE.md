# Fase 1 — Revisión de los criterios de salida

Fecha: 2026-11-27. Criterios tomados de [ROADMAP.md](ROADMAP.md) §3: AC-F1; AC-SUB-01…08; ISO-01…29; AC-RBAC-07/08; «el superadmin crea un tenant y el administrador entra».

## Resultado

**Técnicamente completa, con excepciones declaradas** (lo que depende de módulos de fases posteriores o de una decisión pendiente). El cierre formal requiere: CI de GitHub en verde sobre el último commit y tu aprobación de las excepciones y de las decisiones del §5.

Leyenda: ✅ demostrado por pruebas · 🟡 demostrado en parte · ⏳ depende de una fase posterior · ➖ no aplica

## 1. Aprovisionamiento y acceso

| Criterio | Estado | Evidencia |
|---|---|---|
| El superadministrador crea un restaurante y el administrador entra | ✅ | `test_flujo_de_punta_a_punta…`, `test_alta_por_api_idempotente`; recorrido en navegador |
| AC-F1 (invitación, ingreso, solo sus datos) | ✅ | `test_provisioning.py` |
| AC-F1b (repetir no duplica) | ✅ | idem, incluida la concurrencia |
| AC-F1c (el barrido completa un alta interrumpida) | ✅ | `test_el_barrido_completa…`; entrega «al menos una vez» (D-25) |

## 2. Suscripción

| Criterio | Estado | Evidencia y alcance |
|---|---|---|
| AC-SUB-01 vence hoy → gracia con aviso | ✅ | `test_billing.py`, avisos en `test_phase1_closure.py`, aviso en el panel |
| AC-SUB-02 restringida: crear 402, cobrar lo abierto funciona | 🟡 | El mecanismo (`create` 402, `settle` permitido) está probado; **no hay pedidos ni cobros** (fase 3) |
| AC-SUB-03 cerrar caja restringida | ⏳ | No existe la caja (fase 4) |
| AC-SUB-04 exportar restringido | 🟡 | La exportación funciona en restringido; **aún no hay ventas que exportar** |
| AC-SUB-05 reportar → verificar → reactivar sin reiniciar | ✅ | `test_ac_sub_05…`; recorrido en navegador |
| AC-SUB-06 nada se elimina | ✅ | Ningún proceso borra datos; `test_suspender_reactivar_y_cancelar`. No se simularon 12 meses |
| AC-SUB-07 cambio de plan con exceso | ✅ | `test_billing.py` y API |
| AC-SUB-08 evaluación repetible | ✅ | `test_evaluacion_programada…`, avisos sin duplicar |
| AC-SUB-09, 10 (citados en la estrategia de pruebas) | ⏳ | Necesitan pedidos y cajas. En AC-SUB-10 el ingreso no devuelve 403: se bloquea cada operación y el panel muestra «sin acceso» |
| AC-SUB-11 corte controlado | ✅ | Con operaciones abiertas simuladas |

## 3. Aislamiento (ISO-01…29)

| Pruebas | Estado | Nota |
|---|---|---|
| ISO-01…06, 08, 09, 11, 13, 15, 16, 17, 20, 22…26, 29 | ✅ | |
| ISO-07 sucursal manipulada en cuerpo, consulta y cabecera | ✅ | `test_iso07…` |
| ISO-10 exportaciones sin cruces | ✅ | Solo existe la exportación; los reportes llegan en la fase 7 y deberán repetirla |
| ISO-12 conexión reutilizada por PgBouncer | ✅ | Suite completa ejecutada a través de PgBouncer en modo transacción |
| ISO-14 token QR | ⏳ | El menú QR es de una fase posterior |
| ISO-18 puentes solo del tenant del contexto | 🟡 | `billing.report_payment` ✅; `metrics.record_usage` no existe todavía |
| ISO-19 revisión de funciones privilegiadas | ✅ | Todas: `search_path` fijo, sin SQL dinámico ni listas, sin ejecución pública |
| ISO-21 sesión de soporte | ➖ | El soporte no está aprobado (O-11) y no se construyó |
| ISO-27 sin consultas a tablas de tenant antes del contexto | ✅ | Capturando el SQL real |
| ISO-28 fallos de ingreso indistinguibles | ✅ | Mismo cuerpo; tiempos comparados con margen amplio (×3), no es un análisis estadístico |

## 4. Permisos, tiempo real y entregables

| Criterio o entregable | Estado | Nota |
|---|---|---|
| AC-RBAC-07 el único propietario no se puede quitar | ✅ | Incluida la concurrencia (se encontró y corrigió un fallo) |
| AC-RBAC-08 módulo desactivado → 403 | ✅ | Mecanismo probado; no hay endpoints de inventario |
| AC-RBAC-05, 06, 09, 13, 14 | ✅ | `test_permissions.py`, `test_roles.py` |
| AC-RBAC-04 cambio de rol en menos de 5 s | 🟡 | HTTP inmediato; el WebSocket no vuelve a comprobar permisos |
| AC-RT-11, 14, 15 outbox sin huecos y reanudación | ✅ | Servidor y cliente |
| Identidad, 2FA, recuperación, PIN, terminales | ✅ | Procedimiento en [RECUPERACION_SEGUNDO_FACTOR.md](RECUPERACION_SEGUNDO_FACTOR.md) |
| Selector de sucursal y edición de roles | ✅ | |
| Plataforma y cobranza manual | ✅ | Sin comprobante adjunto (pantalla #7): no hay almacenamiento de archivos |
| Portal restringido (#6, #8, #9) | 🟡 | Aviso, «Mi suscripción» y pantalla de sin acceso; no replican los diseños |
| Auditoría, outbox, idempotencia, notificaciones, canal `tenant`, exportación | ✅ | La idempotencia por llave está disponible como servicio; hoy la usan las escrituras con llave propia (alta y pagos) |

## 5. Pendiente de tu decisión

1. Aprobar las excepciones ⏳ y 🟡 anteriores.
2. Medios de verificación de identidad del procedimiento de recuperación (§2 del documento).
3. Duración de la sesión con PIN (hoy 30 minutos, D-41).
4. Revisar la transcripción de la matriz de permisos (`apps/core/catalog.py`).
5. Proveedor de correo (O-08): sin él, las invitaciones y recuperaciones solo se ven en la consola.

## 6. Fallos encontrados durante el cierre y corregidos

| Fallo | Cómo se detectó |
|---|---|
| Dos propietarios podían destituirse a la vez y dejar el restaurante sin ninguno | Prueba de concurrencia |
| Los avisos en vivo se cortaban a los pocos segundos de inactividad (límite de lectura de redis-py 8) | Prueba manual en el navegador; ahora hay prueba automática |
| El tipo de evento sobrescribía el campo que usaba el cliente: el navegador ignoraba los avisos | La misma prueba |

## 7. Verificación

Ejecutada sobre el último commit: réplica local del flujo de CI desde un clon limpio con base vacía, y la suite del backend a través de PgBouncer. Los resultados se informan en la entrega; **el CI de GitHub no se ha observado desde aquí** (repositorio privado).
