# Auditoría técnica profunda

Segunda revisión de la especificación de RestoOS, orientada a defectos que una validación de referencias y diagramas no detecta. Fecha: 2026-11-22. **No se escribió código** ni se crearon modelos o migraciones.

## 1. Método y alcance

Se revisaron los 16 documentos con cuatro técnicas: (1) razonamiento sobre concurrencia, aislamiento y privilegios; (2) contraste entre documentos que describen lo mismo; (3) revisión de cada flujo contra el modelo de datos y las reglas; (4) búsqueda automática de términos obsoletos. Se conservó lo correctamente diseñado y solo se modificó lo que lo necesitaba.

| Qué se ejecutó de verdad | Resultado |
|---|---|
| Verificación de IDs, referencias cruzadas y secciones (guion) | Ver §4 |
| Sintaxis de los diagramas Mermaid con Mermaid 10.9 (navegador) | Ver §4 |
| Cobertura de la matriz de tablas contra el modelo (guion) | Sin tablas faltantes |
| Aritmética de la fórmula de efectivo esperado y del reparto de cuentas (guion) | 985 y −2; el total se conserva en los 4 casos probados |
| Simulación didáctica del orden de confirmación (guion) | `bigserial` omite un evento; el contador por flujo no |
| Búsqueda de términos obsoletos tras los cambios | Corregidos los hallazgos de la búsqueda |

| Qué **no** se ejecutó | Motivo |
|---|---|
| Ninguna prueba contra PostgreSQL, Django, Channels ni Celery | No existe código ni base de datos del producto |
| Políticas RLS, triggers, funciones `SECURITY DEFINER`, contador de eventos | Solo están **especificados**; su corrección se demostrará con ISO-01…22, las pruebas de integridad y de concurrencia en las fases 0 a 3 |
| Contención del contador de eventos y rendimiento | Requiere pruebas de carga (fase 3 y 8A) |
| Revisión por un especialista en seguridad, contabilidad o normativa | No realizada |

Un diagrama que parsea **no** demuestra que la lógica sea correcta; la lógica se revisó por razonamiento y por los ejemplos numéricos indicados.

## 2. Resumen

| ID | Hallazgo | Gravedad |
|---|---|---|
| AT-01 | El rol de plataforma con `BYPASSRLS` podía leer todos los tenants | Crítica |
| AT-02 | El aprovisionamiento suponía una transacción entre dos conexiones | Alta |
| AT-03 | La identidad con correo único global mezclaba credenciales y datos personales | Alta |
| AT-04 | Faltaba definir cómo un tenant lee o escribe datos de plataforma | Alta |
| AT-05 | La sesión de soporte usaba privilegios de plataforma | Alta |
| AT-06 | Dos políticas de PIN distintas | Alta |
| AT-07 | Los campos `before` y `after` de la auditoría podían guardar secretos | Media |
| AT-08 | "Registro inmutable" sin mecanismo en PostgreSQL ni Django | Alta |
| AT-09 | RLS: claves compuestas imposibles, `branch_id` supuesto heredado y tablas con `tenant_id` nulo | Media |
| AT-10 | El token QR se describía como firmado y también como hash almacenado | Media |
| AT-11 | Riesgo residual de RLS basada en variable de sesión | Media |
| AT-12 | `outbox_events.seq` como `bigserial` no garantiza reanudación correcta | Crítica |
| AT-13 | La reanudación dependía de Redis | Alta |
| AT-14 | Se confundían tres tipos de confirmación | Media |
| AT-15 | Contradicción entre eventos asíncronos y efectos dentro de la transacción | Media |
| AT-16 | Retención de claves de idempotencia incompatible con la cola offline | Alta |
| AT-17 | La cola offline permitía mostrar como confirmado lo no aceptado | Alta |
| AT-18 | Dos estados de preparación (`order_items` y `kitchen_ticket_items`) | Alta |
| AT-19 | La unicidad de mesas no cubría mesas unidas | Media |
| AT-20 | Caja sin denominaciones | Alta |
| AT-21 | `stock_transfers` sin líneas | Alta |
| AT-22 | `receipts` mezclaba pedidos, pagos y reportes de caja | Alta |
| AT-23 | `unit_conversions.tenant_id` nulo | Media |
| AT-24 | `payment_allocations` sin restricciones | Alta |
| AT-25 | `tips` duplicaba lo registrado en el pago | Media |
| AT-26 | Reservas con una sola mesa | Media |
| AT-27 | No había una matriz de tablas con el aislamiento declarado | Alta |
| AT-28 | RN-ORD-13 y F6 definían distinto el cierre del pedido | Alta |
| AT-29 | Todos los reembolsos afectaban el efectivo esperado | Alta |
| AT-30 | El efectivo esperado era ambiguo | Alta |
| AT-31 | Las devoluciones de stock no seguían la etapa real de preparación | Alta |
| AT-32 | Las restricciones de suscripción no garantizaban cerrar lo pendiente sin abrir nada nuevo | Alta |
| AT-33 | Propietario y administrador no podían trabajar en caja | Media |
| AT-34 | Gerente y encargado de sucursal eran casi idénticos | Media |
| AT-35 | Con un solo supervisor, SoD-1 lo bloqueaba o inducía a compartir PIN | Alta |
| AT-36 | Autorización en distintas sucursales sin acotar | Media |
| AT-37 | Cocina podía ver costos al leer recetas | Media |
| AT-38 | Matriz, backend y menú podían divergir; roles personalizados sin reglas | Media |
| AT-39 | Permisos que quedaron sin decidir | Baja |
| AT-40 | El piloto aparecía al final de la fase 4 y de la fase 8 | Media |
| AT-41 | Diez dependencias hacia adelante entre fases | Alta |
| AT-42 | Operación con PgBouncer, ASGI y conciliación | Media |

Total: 42 hallazgos (2 crítica, 22 alta, 17 media, 1 baja).

## 3. Hallazgos

### Seguridad y multi-tenant

#### AT-01 — El rol de plataforma con `BYPASSRLS` podía leer todos los tenants

- **Problema:** El rol de plataforma con `BYPASSRLS` podía leer todos los tenants
- **Documento y sección:** DECISIONES_TECNICAS P-02; MODELO_MULTI_TENANT §4, §7, §9
- **Gravedad:** Crítica
- **Explicación técnica:** Un rol con `BYPASSRLS` ignora todas las políticas. Cualquier fallo en la API de plataforma (inyección, endpoint sin permiso, credencial robada) exponía pedidos, clientes, ventas y empleados de todos los restaurantes. Es justo el escenario que RLS debía impedir.
- **Solución recomendada:** Ningún rol de aplicación omite RLS. `restoos_platform` solo accede a tablas de plataforma. Lo que la plataforma necesita de un tenant se resuelve con funciones `SECURITY DEFINER` de alcance de un tenant, vistas filtradas y tareas del propio tenant. Soporte y exportación usan `restoos_app` con contexto de un único tenant. Existe un rol de emergencia fuera de la aplicación.
- **Cambios realizados:** P-02 reescrita; MODELO_MULTI_TENANT §4 reescrito (roles, mecanismo por necesidad, puentes en ambos sentidos, riesgos residuales); §7 y §9 ajustados; ISO-16 a ISO-22; SEG-11 y SEG-14; C-18.
- **Decisión que necesita aprobación:** P-02 (revisada), O-23 (procedimiento de `restoos_breakglass`).

#### AT-02 — El aprovisionamiento suponía una transacción entre dos conexiones

- **Problema:** El aprovisionamiento suponía una transacción entre dos conexiones
- **Documento y sección:** FLUJOS_OPERATIVOS F1; DECISIONES_TECNICAS
- **Gravedad:** Alta
- **Explicación técnica:** Los alias `default` y `platform` son conexiones distintas; no comparten una transacción atómica. Un alta podía quedar con el tenant creado y sin sembrar (o al revés).
- **Solución recomendada:** Todo el trabajo de base de datos del alta ocurre en **una sola conexión** (`platform`): tablas de plataforma más la función idempotente `provisioning.seed_tenant`. Los efectos externos (correo, almacenamiento) van **después del `COMMIT`** con un trabajo reanudable (`provisioning_jobs`) y un barrido. Regla general: ninguna operación lógica abarca dos alias.
- **Cambios realizados:** F1 reescrito con diagrama, tabla de recuperación por punto de falla y criterios AC-F1b y AC-F1c; entidades `provisioning_jobs`, `tenant_seed_log`, `auth_tokens`; RF-PLT-19; MODELO_MULTI_TENANT §4.
- **Decisión que necesita aprobación:** P-21.

#### AT-03 — La identidad con correo único global mezclaba credenciales y datos personales

- **Problema:** La identidad con correo único global mezclaba credenciales y datos personales
- **Documento y sección:** MODELO_DATOS §3; SEGURIDAD §2.1; MODELO_MULTI_TENANT
- **Gravedad:** Alta
- **Explicación técnica:** `users` con correo global, datos y membresías en la misma entidad: el rol de aplicación habría podido leer datos de personas de otros restaurantes por una identidad compartida, y un administrador podía alterar la contraseña de alguien que trabaja en otro tenant.
- **Solución recomendada:** Separar: `identities` (plataforma, solo credenciales), `employee_profiles` (tenant, datos personales), `memberships` (tenant), `membership_branch_roles`, sesiones y dispositivos. El rol de aplicación **no lee** `identities`: solo funciones de autenticación. Todo dato de negocio referencia `membership_id`. Un administrador desactiva membresías y restablece PIN, no contraseñas.
- **Cambios realizados:** MODELO_DATOS §3 rehecho (con mapa de qué dato pertenece a qué y ER); MODELO_MULTI_TENANT §9.1; SEGURIDAD §2.1; convención de actores en MODELO_DATOS §1; RN-GEN-11; ISO-20; SEG-12; RF-COR-14.
- **Decisión que necesita aprobación:** P-20.

#### AT-04 — Faltaba definir cómo un tenant lee o escribe datos de plataforma

- **Problema:** Faltaba definir cómo un tenant lee o escribe datos de plataforma
- **Documento y sección:** MODELO_MULTI_TENANT §3, §9; MODELO_DATOS §2
- **Gravedad:** Alta
- **Explicación técnica:** El tenant debe ver su plan, reportar pagos y solicitar extensiones; sin un mecanismo explícito se habría dado acceso directo a tablas de plataforma.
- **Solución recomendada:** Vistas `security_barrier` de solo lectura y funciones puente de alcance del tenant actual (`billing.report_payment`, `billing.request_grace_extension`, `metrics.record_usage`, `auth.*`).
- **Cambios realizados:** MODELO_MULTI_TENANT §4.2; columna "acceso de la app" en la matriz de tablas; ISO-18 e ISO-19.
- **Decisión que necesita aprobación:** Dentro de P-02.

#### AT-05 — La sesión de soporte usaba privilegios de plataforma

- **Problema:** La sesión de soporte usaba privilegios de plataforma
- **Documento y sección:** SEGURIDAD §10; DECISIONES O-11
- **Gravedad:** Alta
- **Explicación técnica:** Una "suplantación" con permisos amplios repetía el riesgo de AT-01.
- **Solución recomendada:** Sesión de tenant de solo lectura con `restoos_app`, un único tenant, transacciones `READ ONLY`, 1 hora, motivo y ticket, aprobación opcional del propietario y datos personales enmascarados.
- **Cambios realizados:** SEGURIDAD §10 reescrito; tabla `support_grants`; ISO-21; RF-PLT-17.
- **Decisión que necesita aprobación:** P-22, O-11.

#### AT-06 — Dos políticas de PIN distintas

- **Problema:** Dos políticas de PIN distintas
- **Documento y sección:** SEGURIDAD §2.3 y FLUJOS F7
- **Gravedad:** Alta
- **Explicación técnica:** Un documento bloqueaba la terminal y el otro al usuario tras tres fallos. Bloquear la terminal permite que una persona deje fuera de servicio un POS entero; bloquear solo al usuario no frena la prueba de PIN de varias personas.
- **Solución recomendada:** Política única con tres contadores: usuario en terminal (3 → 5 min, con retroceso), usuario en todas (10 por hora → desbloqueo por administrador) y terminal (20 en 10 minutos).
- **Cambios realizados:** SEGURIDAD §2.3 reescrito; F7; SEG-06; parámetros en REGLAS §17; texto de la pantalla de acceso (#12).
- **Decisión que necesita aprobación:** P-26.

#### AT-07 — Los campos `before` y `after` de la auditoría podían guardar secretos

- **Problema:** Los campos `before` y `after` de la auditoría podían guardar secretos
- **Documento y sección:** SEGURIDAD §8.2
- **Gravedad:** Media
- **Explicación técnica:** Guardar filas completas incluye hashes de contraseña y PIN, secretos 2FA, tokens y datos personales innecesarios.
- **Solución recomendada:** `changes` con solo los campos cambiados y de una **lista permitida por entidad**; denylist adicional por patrones; límite de tamaño; pruebas que modifican campos sensibles y verifican su ausencia.
- **Cambios realizados:** SEGURIDAD §8.2 y nuevo §8.5; SEG-13.
- **Decisión que necesita aprobación:** Dentro de P-10.

#### AT-08 — "Registro inmutable" sin mecanismo en PostgreSQL ni Django

- **Problema:** "Registro inmutable" sin mecanismo en PostgreSQL ni Django
- **Documento y sección:** DECISIONES P-10; SEGURIDAD §8.3; MODELO_DATOS
- **Gravedad:** Alta
- **Explicación técnica:** Revocar `DELETE` no impide `UPDATE`, ni protege al propietario de la tabla, ni cubre cambios de estado legítimos (anular un pago).
- **Solución recomendada:** Cinco clases de tabla (A solo inserción, B transición controlada, C editable hasta finalizar, F configuración, G global), con permisos de columna, triggers de transición, políticas RLS por comando, `AppendOnlyModel` y pruebas con SQL puro. Cada tabla asignada a una clase; las correcciones, por registro compensatorio.
- **Cambios realizados:** MODELO_DATOS §16 (clases, columnas actualizables, correcciones, pruebas); SEGURIDAD §8.6; RN-GEN-12; RNF-16; SEG-15.
- **Decisión que necesita aprobación:** P-10 (revisada).

#### AT-09 — RLS: claves compuestas imposibles, `branch_id` supuesto heredado y tablas con `tenant_id` nulo

- **Problema:** RLS: claves compuestas imposibles, `branch_id` supuesto heredado y tablas con `tenant_id` nulo
- **Documento y sección:** MODELO_MULTI_TENANT §5.1; MODELO_DATOS §1
- **Gravedad:** Media
- **Explicación técnica:** Una clave foránea compuesta `(tenant_id, parent_id)` exige `UNIQUE (tenant_id, id)` en el padre. Los hijos sin `branch_id` propio dependen del padre para filtrar. Una tabla con `tenant_id` nulo mezcla lo global con lo del tenant y complica la política.
- **Solución recomendada:** `UNIQUE (tenant_id, id)` en toda tabla tenant; `branch_id` explícito en cada tabla operativa y clave compuesta incluyéndolo; políticas por comando; **no existen tablas con `tenant_id` nulo** (globales y particulares en tablas distintas).
- **Cambios realizados:** MODELO_MULTI_TENANT §5.1 ampliado; MODELO_DATOS §1; matriz de tablas (§15).
- **Decisión que necesita aprobación:** Dentro de P-02 y P-10.

#### AT-10 — El token QR se describía como firmado y también como hash almacenado

- **Problema:** El token QR se describía como firmado y también como hash almacenado
- **Documento y sección:** MODELO_MULTI_TENANT §10; MODELO_DATOS `qr_tokens`
- **Gravedad:** Media
- **Explicación técnica:** No quedaba claro cómo se resuelve el tenant antes de abrir la transacción.
- **Solución recomendada:** Token firmado con HMAC que lleva `tenant_id` y `token_id`; se verifica la firma, se abre la transacción de ese tenant y se consulta `qr_tokens` bajo RLS para vigencia y revocación.
- **Cambios realizados:** MODELO_MULTI_TENANT §10.
- **Decisión que necesita aprobación:** Dentro de P-02.

#### AT-11 — Riesgo residual de RLS basada en variable de sesión

- **Problema:** Riesgo residual de RLS basada en variable de sesión
- **Documento y sección:** MODELO_MULTI_TENANT §4.5
- **Gravedad:** Media
- **Explicación técnica:** Quien obtenga la credencial de `restoos_app` puede fijar cualquier `app.tenant_id`. RLS protege contra errores de código, no contra una credencial comprometida.
- **Solución recomendada:** Reconocerlo, reducir superficie (red privada, rotación, detección) y evaluar RLS adicional por sucursal después del piloto.
- **Cambios realizados:** MODELO_MULTI_TENANT §4.5; SEGURIDAD amenaza T14.
- **Decisión que necesita aprobación:** O-22.

### Tiempo real, outbox e idempotencia

#### AT-12 — `outbox_events.seq` como `bigserial` no garantiza reanudación correcta

- **Problema:** `outbox_events.seq` como `bigserial` no garantiza reanudación correcta
- **Documento y sección:** TIEMPO_REAL §2, §6; MODELO_DATOS §10; DECISIONES P-04
- **Gravedad:** Crítica
- **Explicación técnica:** El número se asigna al insertar, no al confirmar: la transacción A toma 100, la B toma 101 y B confirma primero. Un consumidor con cursor `101` omite para siempre el `100`. Además era global, no "por tenant". (Una simulación ejecutada reproduce el caso: el `bigserial` omite el 100; el contador por flujo no omite ninguno.)
- **Solución recomendada:** Contador por `(tenant, flujo)` incrementado al final de la transacción con bloqueo hasta el `COMMIT`: `seq` en orden de confirmación, sin huecos y contiguo. El cursor es por flujo. Alternativa descartada por complejidad: horizonte de visibilidad con `pg_snapshot_xmin`.
- **Cambios realizados:** TIEMPO_REAL §2.1 nuevo; `tenant_event_counters`; `outbox_events` con PK `(tenant_id, stream_key, seq)`; ARQUITECTURA §7.3–7.4; AC-RT-11, 14, 15; C-12.
- **Decisión que necesita aprobación:** P-04 (revisada). La contención del contador debe medirse en la fase 3.

#### AT-13 — La reanudación dependía de Redis

- **Problema:** La reanudación dependía de Redis
- **Documento y sección:** TIEMPO_REAL §6, §12
- **Gravedad:** Alta
- **Explicación técnica:** Si Redis se reinicia, los mensajes en vuelo se pierden y el cliente no lo detecta.
- **Solución recomendada:** La reanudación se sirve **desde PostgreSQL** por cursor; Redis solo difunde en vivo. Un hueco de `seq` revela un mensaje perdido. Retención 72 h.
- **Cambios realizados:** TIEMPO_REAL §6 y §12; AC-RT-12, AC-RT-10.
- **Decisión que necesita aprobación:** Dentro de P-04.

#### AT-14 — Se confundían tres tipos de confirmación

- **Problema:** Se confundían tres tipos de confirmación
- **Documento y sección:** TIEMPO_REAL §4–5; REGLAS RN-KDS-7
- **Gravedad:** Media
- **Explicación técnica:** El acuse técnico del mensaje se leía como "cocina recibió". Son hechos distintos: que el mensaje llegó, que una persona aceptó el ticket y que el producto está en preparación.
- **Solución recomendada:** Cuatro niveles: entrega técnica (efímera, no cambia estado), recepción operativa del ticket, preparación y confirmación de cambios o cancelaciones.
- **Cambios realizados:** TIEMPO_REAL §5.1 nuevo y columna de confirmación; `kitchen_ticket_changes`; RN-KDS-7; RF-KDS-06; AC-RT-13.
- **Decisión que necesita aprobación:** Dentro de P-23.

#### AT-15 — Contradicción entre eventos asíncronos y efectos dentro de la transacción

- **Problema:** Contradicción entre eventos asíncronos y efectos dentro de la transacción
- **Documento y sección:** ARQUITECTURA §3 regla 3; FLUJOS F4
- **Gravedad:** Media
- **Explicación técnica:** Se decía que inventario reacciona por eventos y a la vez que descuenta en la misma transacción del envío.
- **Solución recomendada:** Dos vías: manejadores síncronos dentro de la transacción para efectos críticos y outbox para clientes y notificaciones. Si falta receta o conversión, el envío no se bloquea: `consumption_status = skipped` con alerta.
- **Cambios realizados:** ARQUITECTURA §3 y §7.4; RN-INV-2; `order_items.consumption_status`.
- **Decisión que necesita aprobación:** P-31.

#### AT-16 — Retención de claves de idempotencia incompatible con la cola offline

- **Problema:** Retención de claves de idempotencia incompatible con la cola offline
- **Documento y sección:** ARQUITECTURA §7.1; DECISIONES P-05, O-12
- **Gravedad:** Alta
- **Explicación técnica:** Con 48 h de retención y reintentos más largos, una clave purgada permitía duplicar un cobro o una comanda.
- **Solución recomendada:** Retención de 72 h (≥ caducidad de la cola 12 h + 24 h), **clave permanente en la fila de negocio** con `UNIQUE`, y rechazo `410` de operaciones caducadas.
- **Cambios realizados:** ARQUITECTURA §7.1; MODELO_DATOS (`idempotency_key` en pedidos, rondas, pagos, cajas); RN-OFF-2; parámetros.
- **Decisión que necesita aprobación:** P-05 (revisada), P-27, O-21.

#### AT-17 — La cola offline permitía mostrar como confirmado lo no aceptado

- **Problema:** La cola offline permitía mostrar como confirmado lo no aceptado
- **Documento y sección:** FLUJOS F13; pantalla #34; REGLAS
- **Gravedad:** Alta
- **Explicación técnica:** Precio, agotados y mesa modificada no tenían reglas; la pantalla mostraba "Recibido en cocina" para una acción apenas reencolada.
- **Solución recomendada:** Estados honestos, resultado **por línea**, precio de captura estimado sin depender del reloj del dispositivo, reglas por escenario y solo operaciones aditivas encolables.
- **Cambios realizados:** REGLAS §5.3 (RN-OFF-1…10); F13 reescrito; E-36 a E-38; AC-ORD-10 y 11; texto de la pantalla #34 corregido.
- **Decisión que necesita aprobación:** P-27, O-12, O-21.

### Modelo de datos

#### AT-18 — Dos estados de preparación (`order_items` y `kitchen_ticket_items`)

- **Problema:** Dos estados de preparación (`order_items` y `kitchen_ticket_items`)
- **Documento y sección:** MODELO_DATOS §5–6; REGLAS §5.1, §6
- **Gravedad:** Alta
- **Explicación técnica:** Dos escritores para el mismo hecho se desincronizan y producen estados contradictorios.
- **Solución recomendada:** Fuente única: `kitchen_ticket_items.status`. `order_items` solo guarda `service_status`. El estado del ticket se deriva; la lectura combinada se hace por vista.
- **Cambios realizados:** MODELO_DATOS (`order_items`, `kitchen_tickets`, `kitchen_ticket_items`, enumeraciones); REGLAS RN-ORD, RN-KDS-2/4; F5; AC-ORD-06.
- **Decisión que necesita aprobación:** P-23.

#### AT-19 — La unicidad de mesas no cubría mesas unidas

- **Problema:** La unicidad de mesas no cubría mesas unidas
- **Documento y sección:** MODELO_DATOS `table_sessions`; ARQUITECTURA §7.2; REGLAS RN-MES-1
- **Gravedad:** Media
- **Explicación técnica:** Un `UNIQUE` sobre `table_sessions.table_id` no impide que la mesa 5 esté unida a la sesión de la mesa 4.
- **Solución recomendada:** `table_session_tables(table_id) WHERE is_active`; la sesión ya no tiene `table_id`.
- **Cambios realizados:** MODELO_DATOS; ARQUITECTURA §7.2; RN-MES-1; P-06.
- **Decisión que necesita aprobación:** P-06 (revisada).

#### AT-20 — Caja sin denominaciones

- **Problema:** Caja sin denominaciones
- **Documento y sección:** MODELO_DATOS §6; pantallas #31 y #32
- **Gravedad:** Alta
- **Explicación técnica:** La interfaz cuenta billetes y monedas por denominación, pero el modelo solo tenía importes.
- **Solución recomendada:** `currency_denominations` (global), `cash_counts` y `cash_count_lines` para apertura, cierre y arqueos, con restricciones de suma y moneda.
- **Cambios realizados:** MODELO_DATOS §6; RN-CAJ-2, 5, 13; RF-CAJ-07; AC-CAJ-12.
- **Decisión que necesita aprobación:** P-24.

#### AT-21 — `stock_transfers` sin líneas

- **Problema:** `stock_transfers` sin líneas
- **Documento y sección:** MODELO_DATOS §7; REGLAS RN-INV-13
- **Gravedad:** Alta
- **Explicación técnica:** No existía dónde guardar productos, unidades, cantidades enviadas y recibidas ni la diferencia.
- **Solución recomendada:** `stock_transfer_lines` con cantidades, diferencia, movimientos y ajuste asociados; estados `partially_received`.
- **Cambios realizados:** MODELO_DATOS §7; RN-INV-13; RF-INV-08.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-22 — `receipts` mezclaba pedidos, pagos y reportes de caja

- **Problema:** `receipts` mezclaba pedidos, pagos y reportes de caja
- **Documento y sección:** MODELO_DATOS `receipts`
- **Gravedad:** Alta
- **Explicación técnica:** Un reporte X/Z pertenece a una sesión de caja, no a un pedido; y una cuenta dividida genera varios comprobantes.
- **Solución recomendada:** `receipts` siempre de un pedido; `receipt_payments` vincula pagos; reportes X/Z en `cash_session_reports` con único Z por sesión; reimpresión como contador, no como copia nueva.
- **Cambios realizados:** MODELO_DATOS §6; F6.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-23 — `unit_conversions.tenant_id` nulo

- **Problema:** `unit_conversions.tenant_id` nulo
- **Documento y sección:** MODELO_DATOS §7
- **Gravedad:** Media
- **Explicación técnica:** Mezclar lo global y lo del tenant en una tabla obliga a políticas RLS con excepciones y permite que un tenant pise una conversión global.
- **Solución recomendada:** `unit_conversions_global` (solo lectura) y `tenant_unit_conversions` (RLS); resolución específica → tenant → global; el tenant no reemplaza globales.
- **Cambios realizados:** MODELO_DATOS §7; matriz §15.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-24 — `payment_allocations` sin restricciones

- **Problema:** `payment_allocations` sin restricciones
- **Documento y sección:** MODELO_DATOS §6
- **Gravedad:** Alta
- **Explicación técnica:** Sin reglas, las asignaciones podían exceder ítems, porcentajes o el monto del pago.
- **Solución recomendada:** Tipos de asignación con `CHECK` por tipo, un modo de división por pedido, suma exacta por pago (trigger diferido), límites por ítem y porcentaje, reparto en centavos enteros.
- **Cambios realizados:** MODELO_DATOS §6 (subsección de restricciones); RN-PAG-18. Reparto verificado con un guion (el total se conserva en todos los casos probados).
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-25 — `tips` duplicaba lo registrado en el pago

- **Problema:** `tips` duplicaba lo registrado en el pago
- **Documento y sección:** MODELO_DATOS §6
- **Gravedad:** Media
- **Explicación técnica:** La propina estaba en dos lugares.
- **Solución recomendada:** Una sola fuente: `payments.tip_amount`; entrega al personal como movimiento de caja.
- **Cambios realizados:** MODELO_DATOS §6.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-26 — Reservas con una sola mesa

- **Problema:** Reservas con una sola mesa
- **Documento y sección:** MODELO_DATOS §9; REGLAS RN-RES-3
- **Gravedad:** Media
- **Explicación técnica:** La regla permitía unir mesas pero el modelo solo guardaba una.
- **Solución recomendada:** `reservation_tables` con la restricción de exclusión por mesa y rango.
- **Cambios realizados:** MODELO_DATOS §9; ARQUITECTURA §7.2.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-27 — No había una matriz de tablas con el aislamiento declarado

- **Problema:** No había una matriz de tablas con el aislamiento declarado
- **Documento y sección:** MODELO_DATOS (nuevo §15)
- **Gravedad:** Alta
- **Explicación técnica:** Se daba por supuesto que `tenant_id` y `branch_id` se heredaban.
- **Solución recomendada:** Matriz generada de **122 tablas**: ámbito, `tenant_id`, `branch_id`, RLS, FK compuesta, rol de BD y clase de integridad. Un script verificó que toda tabla del modelo figura en la matriz.
- **Cambios realizados:** MODELO_DATOS §15 y §16.
- **Decisión que necesita aprobación:** Sin decisión nueva.

### Reglas operativas

#### AT-28 — RN-ORD-13 y F6 definían distinto el cierre del pedido

- **Problema:** RN-ORD-13 y F6 definían distinto el cierre del pedido
- **Documento y sección:** REGLAS RN-ORD-13, RN-MES-7; FLUJOS F6
- **Gravedad:** Alta
- **Explicación técnica:** RN-ORD-13 exigía pago y entrega; F6 cerraba al saldo cero. Resultado posible: mesa liberada con productos sin entregar.
- **Solución recomendada:** Seis conceptos separados (cuenta pagada, preparación, entrega, cierre operativo, liberación y limpieza de mesa) con su dato y su responsable; el pago no cierra el pedido por sí solo; marca "cobrada · entrega pendiente".
- **Cambios realizados:** REGLAS §5.4 y RN-ORD-12, 13, 16; RN-MES-7; F6; AC-ORD-08; E-41.
- **Decisión que necesita aprobación:** Sin decisión nueva (corrige una contradicción).

#### AT-29 — Todos los reembolsos afectaban el efectivo esperado

- **Problema:** Todos los reembolsos afectaban el efectivo esperado
- **Documento y sección:** REGLAS RN-PAG-9; MODELO_DATOS `refunds`
- **Gravedad:** Alta
- **Explicación técnica:** Un reembolso por transferencia no sale del cajón; restarlo falsea la diferencia de caja.
- **Solución recomendada:** Método de devolución explícito (efectivo, tarjeta, QR, transferencia, otro). Solo el efectivo crea movimiento de caja y exige caja abierta.
- **Cambios realizados:** RN-PAG-9 y RN-PAG-16; `refunds`; AC-CAJ-10 y 11; E-40; RF-POS-11.
- **Decisión que necesita aprobación:** P-24.

#### AT-30 — El efectivo esperado era ambiguo

- **Problema:** El efectivo esperado era ambiguo
- **Documento y sección:** REGLAS RN-CAJ-4
- **Gravedad:** Alta
- **Explicación técnica:** No se distinguían importe aplicado, propina, importe entregado y cambio, ni qué es venta, cobro o movimiento físico.
- **Solución recomendada:** Fórmula única con fuentes por término y la identidad `entregado − cambio = importe + propina`; glosario venta/cobro/movimiento (RN-PAG-17). Ejemplo numérico comprobado con un guion: esperado 985 y diferencia −2.
- **Cambios realizados:** REGLAS §8 (tabla de fórmulas) y RN-PAG-2, 17; `payments.tip_amount`; `cash_movements`; AC-CAJ-09; F8.
- **Decisión que necesita aprobación:** P-24.

#### AT-31 — Las devoluciones de stock no seguían la etapa real de preparación

- **Problema:** Las devoluciones de stock no seguían la etapa real de preparación
- **Documento y sección:** REGLAS RN-ORD-7, RN-INV-3
- **Gravedad:** Alta
- **Explicación técnica:** La etapa se decidía al solicitar, pero la cocina puede cambiar de estado antes de la autorización; y la cocina puede haber empezado sin marcarlo.
- **Solución recomendada:** La etapa se calcula **al autorizar**, bloqueando el ítem de cocina. Cocina `pending` → reversa inmediata; `received` → depende de la confirmación `already_started` (o merma si no confirma en el tiempo configurado); `preparing`/`ready` → merma.
- **Cambios realizados:** RN-ORD-7, 17, 18; RN-INV-3; `item_voids` y `kitchen_ticket_changes`; AC-ORD-09; E-42.
- **Decisión que necesita aprobación:** P-23; parámetro `void_ack_timeout`.

#### AT-32 — Las restricciones de suscripción no garantizaban cerrar lo pendiente sin abrir nada nuevo

- **Problema:** Las restricciones de suscripción no garantizaban cerrar lo pendiente sin abrir nada nuevo
- **Documento y sección:** REGLAS RN-SUB-5, 6, 11; ARQUITECTURA §4
- **Gravedad:** Alta
- **Explicación técnica:** No había clasificación de operaciones; una nueva ronda sobre una mesa abierta, abrir caja o reabrir una cuenta eran ambiguos. La restricción podía aplicarse a mitad del servicio.
- **Solución recomendada:** Cinco clases (`read`, `export`, `settle`, `admin`, `create`) declaradas en cada endpoint; `create` bloqueada, `settle` permitida; en `suspended`, acceso limitado a quien tiene pendientes propios; corte controlado.
- **Cambios realizados:** RN-SUB-5, 6, 11 y tabla de clasificación; ARQUITECTURA §4; AC-SUB-09, 10, 11; SEG-16.
- **Decisión que necesita aprobación:** P-29.

### Roles y permisos

#### AT-33 — Propietario y administrador no podían trabajar en caja

- **Problema:** Propietario y administrador no podían trabajar en caja
- **Documento y sección:** MATRIZ §3.4
- **Gravedad:** Media
- **Explicación técnica:** Un dueño que atiende la caja en un negocio pequeño no tenía forma de cobrar.
- **Solución recomendada:** Roles aditivos (asignarle además CAJ en la sucursal); SoD-1 por acción. Alternativa descartada: darles `pos.*` por defecto.
- **Cambios realizados:** Nota en MATRIZ §3.4 y propuesta M-1.
- **Decisión que necesita aprobación:** Propuesta M-1 (pendiente).

#### AT-34 — Gerente y encargado de sucursal eran casi idénticos

- **Problema:** Gerente y encargado de sucursal eran casi idénticos
- **Documento y sección:** MATRIZ §2
- **Gravedad:** Media
- **Explicación técnica:** Dos roles sin diferencia real.
- **Solución recomendada:** Diferencias definidas: configuración local, altas de personal operativo y límite de autorización.
- **Cambios realizados:** MATRIZ §2 y §2.1; M-2.
- **Decisión que necesita aprobación:** Propuesta M-2.

#### AT-35 — Con un solo supervisor, SoD-1 lo bloqueaba o inducía a compartir PIN

- **Problema:** Con un solo supervisor, SoD-1 lo bloqueaba o inducía a compartir PIN
- **Documento y sección:** MATRIZ §6; FLUJOS F7
- **Gravedad:** Alta
- **Explicación técnica:** Si el único supervisor es quien solicita, no puede autorizar; la salida informal es compartir PIN.
- **Solución recomendada:** Aprobación remota por otra persona con su propio PIN; opción de autoaprobación de bajo importe, desactivada por defecto, con registro de severidad alta.
- **Cambios realizados:** SoD-1, 11, 12, 13; F7; E-39; AC-RBAC-10.
- **Decisión que necesita aprobación:** P-25, O-19.

#### AT-36 — Autorización en distintas sucursales sin acotar

- **Problema:** Autorización en distintas sucursales sin acotar
- **Documento y sección:** MATRIZ §5
- **Gravedad:** Media
- **Explicación técnica:** Un supervisor de una sucursal podría aprobar operaciones de otra.
- **Solución recomendada:** El autorizador debe tener el permiso en la sucursal de la operación; los permisos no se combinan entre sucursales.
- **Cambios realizados:** RB-7, RB-8; SoD-11; AC-RBAC-11.
- **Decisión que necesita aprobación:** Sin decisión nueva.

#### AT-37 — Cocina podía ver costos al leer recetas

- **Problema:** Cocina podía ver costos al leer recetas
- **Documento y sección:** MATRIZ §3.5; SoD-4
- **Gravedad:** Media
- **Explicación técnica:** Leer una receta implica ver `unit_cost` si el serializador no filtra campos.
- **Solución recomendada:** Seguridad a nivel de campo gobernada por `costs.view` y `profit.view`.
- **Cambios realizados:** MATRIZ §4.1; AC-RBAC-12.
- **Decisión que necesita aprobación:** M-5.

#### AT-38 — Matriz, backend y menú podían divergir; roles personalizados sin reglas

- **Problema:** Matriz, backend y menú podían divergir; roles personalizados sin reglas
- **Documento y sección:** MATRIZ §7, §10
- **Gravedad:** Media
- **Explicación técnica:** Tres listas mantenidas a mano.
- **Solución recomendada:** Catálogo de permisos versionado del que se generan roles, menú y pruebas; reglas para roles personalizados.
- **Cambios realizados:** MATRIZ §7 y §11; SoD-13; AC-RBAC-13, 14.
- **Decisión que necesita aprobación:** P-30.

#### AT-39 — Permisos que quedaron sin decidir

- **Problema:** Permisos que quedaron sin decidir
- **Documento y sección:** MATRIZ §3
- **Gravedad:** Baja
- **Explicación técnica:** Tres puntos que se señalan pero no se aplican.
- **Solución recomendada:** Documentados como propuestas M-8, M-9 y M-10 sin cambiar celdas.
- **Cambios realizados:** MATRIZ §11.
- **Decisión que necesita aprobación:** M-8, M-9, M-10 (pendientes).

### Roadmap y operación

#### AT-40 — El piloto aparecía al final de la fase 4 y de la fase 8

- **Problema:** El piloto aparecía al final de la fase 4 y de la fase 8
- **Documento y sección:** ROADMAP §6, §10
- **Gravedad:** Media
- **Explicación técnica:** Un MVP funcional no es un producto endurecido ni un lanzamiento.
- **Solución recomendada:** Cuatro hitos: H1 MVP funcional, H2 prueba interna, H3 piloto controlado, H4 lanzamiento comercial; fase 8 dividida en 8A y 8B.
- **Cambios realizados:** ROADMAP §1, §10, §14; MODELO_NEGOCIO; RESUMEN.
- **Decisión que necesita aprobación:** P-28.

#### AT-41 — Diez dependencias hacia adelante entre fases

- **Problema:** Diez dependencias hacia adelante entre fases
- **Documento y sección:** ROADMAP
- **Gravedad:** Alta
- **Explicación técnica:** Por ejemplo, anular ítems enviados (fase 3) requería el motor de autorizaciones que estaba en la fase 4.
- **Solución recomendada:** Se movió o dividió lo necesario y se añadió una matriz de dependencias.
- **Cambios realizados:** ROADMAP §1, §15 y las tablas de fases 1–4.
- **Decisión que necesita aprobación:** P-28.

#### AT-42 — Operación con PgBouncer, ASGI y conciliación

- **Problema:** Operación con PgBouncer, ASGI y conciliación
- **Documento y sección:** ARQUITECTURA §4, §9, §12
- **Gravedad:** Media
- **Explicación técnica:** Cursores del lado del servidor, `SET` de sesión y consumidores asíncronos rompen el contexto de tenant; los totales derivados no tenían conciliación.
- **Solución recomendada:** Reglas de PgBouncer en modo transacción, gestor `tenant_transaction` para ASGI y conciliación nocturna de invariantes que alerta sin corregir en silencio.
- **Cambios realizados:** ARQUITECTURA §4, §9, §12, §15.
- **Decisión que necesita aprobación:** Dentro de P-03 y P-12.

## 4. Verificación final (ejecutada el 2026-11-22)

| Comprobación | Resultado |
|---|---|
| Identificadores `A-`, `P-`, `O-` referenciados y definidos | 69 de 69 (15 aprobadas, 31 propuestas, 23 abiertas) |
| Reglas `RN-*` | 171 de 171 |
| `ISO-*`, `SEG-*`, `SoD-*`, `E-*`, `RB-*`, `RF-*`, `RNF-*` | 22, 16, 13, 42, 8, 122 y 18 definidos; ninguno referenciado sin definir |
| `AC-*` | 63 definidos; las referencias sin definir son prefijos usados como rango (`AC-SUB`, `AC-RT`…) o criterios en línea de F1 (`AC-F1b`, `AC-F1c`) |
| Referencias de sección (`DOCUMENTO §n`) | 0 rotas |
| Orden y duplicados de encabezados de nivel 2 | Sin duplicados ni desorden |
| Diagramas Mermaid | 35 de 35 parsean (Mermaid 10.9). **Parsear no prueba que la lógica sea correcta** |
| Cobertura de la matriz de tablas | 122 tablas; ninguna del modelo falta |
| Términos obsoletos (`user_branch_role`, `prep_status` como campo vigente, `BYPASSRLS` para plataforma, `bigserial` como solución, ISO-01…15, 48 h, `tips`) | Solo quedan en explicaciones de lo retirado |
| Fórmula de efectivo esperado y reparto de cuentas | Comprobadas con guion |

## 5. Decisiones que necesitan aprobación

Ninguna se da por aprobada. Entre alternativas, se recomienda una y se conserva el estado de propuesta.

| Decisión | Cambio | Alternativa | Recomendación |
|---|---|---|---|
| P-02 (revisada) | Sin `BYPASSRLS` en roles de aplicación; plataforma sin acceso a negocio | Mantener `BYPASSRLS` con auditoría | Aprobar la revisión |
| P-04 (revisada) | Contador por flujo, reanudación desde PostgreSQL | `bigserial` con horizonte de visibilidad | Aprobar; medir contención en la fase 3 |
| P-05, P-06, P-10 (revisadas) | Claves permanentes, unicidad por mesa activa, clases de integridad | — | Aprobar |
| P-20 | Identidad global mínima y membresías | Cuenta separada por tenant | Aprobar (la alternativa duplica contraseñas y 2FA) |
| P-21 | Aprovisionamiento en una transacción y trabajo reanudable | Saga completa con compensaciones | Aprobar |
| P-22 | Soporte de solo lectura con `restoos_app` | Suplantación con permisos de plataforma | Aprobar; pendiente O-11 |
| P-23 | Fuente única de preparación | Estado duplicado con sincronización | Aprobar |
| P-24 | Caja por denominación, fórmula única, reembolsos por método | — | Aprobar |
| P-25 | Aprobación remota; autoaprobación opcional | Autoaprobación libre; solo segundo supervisor presencial | Aprobar la remota; decidir O-19 |
| P-26 | Política única de PIN | Bloqueo de terminal | Aprobar |
| P-27 | Cola offline de 12 h, retención de 72 h, precio de captura | Precio vigente al procesar; más corta | Aprobar; decidir O-21 |
| P-28 | Cuatro hitos; fase 8 en 8A y 8B | Un único hito de piloto | Aprobar |
| P-29 | Clasificación de operaciones y corte controlado | Bloqueo inmediato | Aprobar |
| P-30 | Catálogo de permisos como fuente única | Listas manuales | Aprobar |
| P-31 | Eventos síncronos y outbox | Todo por outbox | Aprobar |
| O-19 a O-23 | Autoaprobación, métricas de venta, cola offline, RLS por sucursal, procedimiento de emergencia | — | Decidir en las fases indicadas |
| M-8, M-9, M-10 | Acotar cobro de delivery, exportación del auditor, aprobación de gastos | — | Decidir; no aplicadas |

## 6. Límites de esta auditoría

1. No se ejecutó nada contra PostgreSQL, Django, Channels ni Celery. Todo lo descrito como mecanismo (RLS, triggers, funciones, contador) es **especificación**; se validará con las pruebas ISO, de integridad y de concurrencia.
2. La contención del contador de eventos por flujo es una hipótesis razonada; debe medirse.
3. Un administrador de base de datos con privilegios altos puede alterar datos; no hay cadena de hashes (A-14).
4. Los valores por defecto de parámetros (topes, tiempos) son propuestas.
5. Las 50 pantallas no se rehicieron: solo se corrigieron los textos que contradecían las reglas (#12 y #34). Las demás pantallas conservan los ajustes anotados en INVENTARIO_PANTALLAS.
6. Los documentos no fueron revisados por especialistas en seguridad, contabilidad ni normativa de Bolivia.
