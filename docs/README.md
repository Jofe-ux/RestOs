# RestoOS — Documentación maestra

Plataforma SaaS multi-restaurante (nombre provisional). Esta carpeta es la especificación de referencia para todas las fases de implementación. **No existe código del producto todavía**; los diseños HTML son referencia visual.

## Estructura del repositorio

```
RestaurantOs/
├─ docs/                                  ← esta documentación
├─ INTERFACES_AUDITORIA.md                ← informe previo (histórico; ver NORMALIZACION_INTERFACES.md)
├─ stitch_saas_restaurant_management_platform_ux_ui/
│   ├─ culinary_operations/DESIGN.md      ← sistema de diseño (referencia visual principal)
│   └─ <pantalla>/code.html (+ screen.png en algunas)
└─ stitch_respaldo_previo_a_normalizacion/ ← copia de las pantallas antes de normalizarlas
```

## Orden de lectura sugerido

| # | Documento | Para qué sirve |
|---|---|---|
| 1 | [RESUMEN_EJECUTIVO](RESUMEN_EJECUTIVO.md) | Visión, estado, riesgos y decisiones pendientes en dos páginas |
| 2 | [MODELO_NEGOCIO](MODELO_NEGOCIO.md) | Actores, planes, módulos, ciclo de suscripción y cobranza manual |
| 3 | [DECISIONES_TECNICAS](DECISIONES_TECNICAS.md) | Decisiones aprobadas (A), propuestas (P) y abiertas (O); contradicciones resueltas |
| 4 | [ARQUITECTURA_TECNICA](ARQUITECTURA_TECNICA.md) | Monolito modular, stack, idempotencia, concurrencia, Celery, integraciones, infraestructura |
| 5 | [MODELO_MULTI_TENANT](MODELO_MULTI_TENANT.md) | RLS, roles de base de datos, contexto de tenant en HTTP, WebSocket y Celery, pruebas ISO |
| 6 | [SEGURIDAD](SEGURIDAD.md) | Autenticación, sesiones, PIN, auditoría, retención, sesión de soporte |
| 7 | [MATRIZ_ROLES_PERMISOS](MATRIZ_ROLES_PERMISOS.md) | 13 roles, permisos por módulo, permisos especiales, separación de funciones |
| 8 | [MODELO_DATOS](MODELO_DATOS.md) | Entidades, relaciones (Mermaid), restricciones, estados |
| 9 | [REGLAS_NEGOCIO](REGLAS_NEGOCIO.md) | Reglas numeradas, máquinas de estado, casos excepcionales, criterios |
| 10 | [FLUJOS_OPERATIVOS](FLUJOS_OPERATIVOS.md) | 13 flujos de extremo a extremo con diagramas |
| 11 | [TIEMPO_REAL](TIEMPO_REAL.md) | Eventos, canales, reanudación, duplicados, notificaciones |
| 12 | [REQUISITOS_FUNCIONALES](REQUISITOS_FUNCIONALES.md) | Requisitos por módulo, historias, requisitos no funcionales |
| 13 | [ROADMAP](ROADMAP.md) | Fases, dependencias, criterios de salida, pruebas, riesgos |
| 14 | [INVENTARIO_PANTALLAS](INVENTARIO_PANTALLAS.md) | Clasificación de las 50 pantallas |
| 15 | [NORMALIZACION_INTERFACES](NORMALIZACION_INTERFACES.md) | Qué se cambió en los diseños y qué queda pendiente |
| 16 | [CONTROL_CALIDAD](CONTROL_CALIDAD.md) | Comprobaciones de coherencia entre documentos y limitaciones |
| 17 | [AUDITORIA_TECNICA_PROFUNDA](AUDITORIA_TECNICA_PROFUNDA.md) | Hallazgos de la auditoría técnica, correcciones y decisiones pendientes |
| 18 | [FASE_0_RESULTADOS](FASE_0_RESULTADOS.md) | Qué se implementó en la fase 0, evidencia ejecutada y pendientes |

## Convenciones

| Convención | Significado |
|---|---|
| `A-xx` / `P-xx` / `O-xx` | Decisión aprobada / propuesta por aprobar / abierta (DECISIONES_TECNICAS) |
| `RN-<área>-<n>` | Regla de negocio (REGLAS_NEGOCIO) |
| `RF-<módulo>-<n>` | Requisito funcional (REQUISITOS_FUNCIONALES) |
| `AC-…` | Criterio de aceptación (formato Dado / Cuando / Entonces) |
| `ISO-nn` | Prueba de aislamiento multi-tenant, ISO-01 a ISO-22 (MODELO_MULTI_TENANT §11) |
| `SEG-nn` | Requisito de seguridad verificable (SEGURIDAD §13) |
| `SoD-n` | Regla de separación de funciones (MATRIZ_ROLES_PERMISOS §6) |
| `E-nn` | Caso excepcional (REGLAS_NEGOCIO §16) |
| `RN-OFF-n` | Regla de comandas encoladas sin conexión (REGLAS_NEGOCIO §5.3) |
| `H1…H4` | Hitos: MVP funcional, prueba interna, piloto controlado, lanzamiento comercial (ROADMAP §1) |
| `F1…F13` | Flujo operativo (FLUJOS_OPERATIVOS) |
| `#n` | Número de pantalla del INVENTARIO_PANTALLAS |
| `§` | Sección del documento citado |

## Reglas de mantenimiento

1. Un cambio de decisión se registra primero en DECISIONES_TECNICAS y después se refleja en los demás documentos.
2. Toda regla nueva lleva identificador y criterio de aceptación.
3. Toda tabla nueva se clasifica (MODELO_MULTI_TENANT §3) y se documenta en MODELO_DATOS.
4. Ninguna funcionalidad se marca como implementada solo porque exista un diseño.
5. Las cifras en pantallas son datos de ejemplo; los precios comerciales no están definidos (O-06).

## Estado de las decisiones

- Aprobadas: 15 (A-01 a A-15).
- Propuestas **aprobadas** el 2026-11-22: 31 (P-01 a P-31, con las correcciones de la auditoría y los ajustes A–F). Propuesta nueva por aprobar: 1 (P-32).
- Abiertas: 23 (O-01 a O-23).
