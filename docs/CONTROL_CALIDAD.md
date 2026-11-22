# Control de calidad documental

Dos revisiones: la inicial (2026-11-21) y la posterior a la auditoría técnica profunda (2026-11-22). Los hallazgos de fondo están en [AUDITORIA_TECNICA_PROFUNDA.md](AUDITORIA_TECNICA_PROFUNDA.md).

## 1. Comprobaciones automáticas (última ejecución: 2026-11-22)

| Comprobación | Resultado |
|---|---|
| Identificadores de decisión `A-`, `P-`, `O-` referenciados y definidos | 69 de 69 (15 aprobadas, 31 propuestas, 23 abiertas) |
| Reglas de negocio `RN-*` | 171 de 171 |
| `ISO-*`, `SEG-*`, `SoD-*`, `E-*`, `RB-*`, `RF-*`, `RNF-*` | Definidos 22, 16, 13, 42, 8, 122 y 18; ninguno referenciado sin definir |
| Criterios `AC-*` | 63 definidos; los prefijos sueltos (`AC-SUB`, `AC-RT`…) se usan como rangos; `AC-F1b` y `AC-F1c` están en línea en F1 |
| Referencias de sección (`DOCUMENTO §n`) | 0 rotas |
| Orden y duplicados de encabezados de nivel 2 | Sin problemas |
| Diagramas Mermaid | 35 de 35 parsean con Mermaid 10.9 |
| Matriz de tablas (MODELO_DATOS §15) contra las tablas del modelo | 122 tablas; ninguna falta |
| Términos retirados (Stripe, PayPal, Virginia, US-East, SHA-256, esquema por tenant) | Solo aparecen como "retirado" |
| Términos obsoletos tras la auditoría (`user_branch_role`, `prep_status` vigente, `BYPASSRLS` en plataforma, `bigserial` como solución, ISO-01…15, 48 h, tabla `tips`) | Solo en explicaciones de lo retirado |
| Fórmula de efectivo esperado y reparto de cuentas | Comprobadas con guion (985 y −2; el total se conserva) |
| Orden de eventos: `bigserial` frente a contador por flujo | Simulación didáctica: el primero omite un evento; el segundo no. **No sustituye una prueba en PostgreSQL** |
| Pantallas inventariadas | 50 de 50 |

## 2. Comprobaciones manuales

| # | Verificación | Resultado |
|---|---|---|
| 1 | Sin contradicciones entre documentos | Las de la primera revisión y las de la auditoría están corregidas (DECISIONES_TECNICAS §4, C-1 a C-18) |
| 2 | Decisiones aprobadas reflejadas | A-01 a A-15 aparecen con valores coherentes |
| 3 | Dependencias de módulos y de fases | MODELO_NEGOCIO §4, ARQUITECTURA §3 y ROADMAP §15 coinciden; se corrigieron diez dependencias hacia adelante |
| 4 | Roles coherentes | 13 roles en todos los documentos; SoD-1…13 |
| 5 | El modelo de datos soporta los flujos | MODELO_DATOS §13 cubre F1–F13, incluidos conteo por denominación, líneas de transferencia, comprobantes y pagos |
| 6 | Reglas de concurrencia en operaciones críticas | ARQUITECTURA §7.2 y §7.3 (orden de bloqueo) |
| 7 | Diseños relacionados con módulos | INVENTARIO_PANTALLAS |
| 8 | Decisiones pendientes explícitas | DECISIONES_TECNICAS §2 y §3; AUDITORIA §5 |

## 3. Limitaciones

| Punto | Detalle |
|---|---|
| Nada del backend existe | RLS, triggers, funciones `SECURITY DEFINER`, el contador de eventos y la idempotencia son **especificación**. Su corrección se demostrará con ISO-01…22, las pruebas de integridad y de concurrencia |
| Diagramas | Un diagrama válido no prueba que la lógica sea correcta |
| Valores por defecto | Los parámetros de REGLAS_NEGOCIO §17 son propuestas, salvo `grace_days` |
| Revisión externa | Ningún especialista en seguridad, contabilidad ni normativa revisó los documentos |
| Pantallas | Solo se revisaron visualmente 17 de 50 tras normalizar; las imágenes `screen.png` de las modificadas están desactualizadas |
| Rendimiento | Los objetivos de ARQUITECTURA §14 no están medidos; la contención del contador por flujo debe medirse en la fase 3 |
