# Seguridad

Alcance: plataforma SaaS multi-tenant con datos comerciales sensibles (ventas, personal, proveedores, clientes). Decisiones aprobadas: A-01, A-14. Propuestas pendientes de aprobación: P-01, P-02, P-10, P-16, P-17.

## 1. Modelo de amenazas

| # | Amenaza | Activo | Controles principales |
|---|---|---|---|
| T1 | Un restaurante accede a datos de otro | Todos | RLS forzada, tenant desde la sesión, claves foráneas compuestas, pruebas ISO (MODELO_MULTI_TENANT §11) |
| T2 | IDs manipulados (IDOR) | Pedidos, clientes, archivos | `404` ante recursos ajenos, pruebas generadas desde OpenAPI, UUID no secuenciales |
| T3 | Empleado excede su rol | Anulaciones, descuentos, costos | RBAC por permiso y sucursal, PIN de supervisor, auditoría |
| T4 | Fraude interno en caja | Efectivo, comprobantes | Separación de estados, sesiones de caja, anulaciones con motivo y autorización, cierres con diferencia registrada |
| T5 | Robo de sesión o credenciales | Cuentas | Cookies `HttpOnly`, 2FA para roles altos, bloqueo por intentos, revocación inmediata |
| T14 | Credencial de `restoos_app` robada (fija cualquier `tenant_id`) | Todos | Red privada, rotación, detección de anomalías; evaluar RLS por sucursal (O-22) |
| T6 | Inyección (SQL, XSS, plantilla) | Backend y frontend | ORM parametrizado, escape por defecto de React, CSP, validación de entrada |
| T7 | Abuso de API (fuerza bruta, scraping, DoS de aplicación) | Disponibilidad | Límites por IP, usuario y token QR; tamaños máximos; paginación |
| T8 | Fuga por exportaciones, reportes, caché o logs | Datos | Reportes ejecutados bajo RLS, caché con prefijo de tenant, logs sin datos personales |
| T9 | Acceso de la plataforma a datos del tenant sin control | Confianza | `restoos_platform` sin privilegios sobre tablas de negocio, sesión de soporte de solo lectura y auditada (§10) |
| T10 | Manipulación del WebSocket | Tiempo real | Validación de `Origin`, sesión en el *handshake*, grupos construidos por el servidor |
| T11 | Duplicación de operaciones por reintento | Dinero, stock | Idempotencia, restricciones únicas |
| T12 | Pérdida de datos | Todo | Respaldos, replicación, prueba de restauración, sin borrado en tablas financieras |
| T13 | Dependencias vulnerables | Cadena de suministro | Revisión continua de dependencias, versiones fijadas, SBOM |

## 2. Autenticación y sesiones

### 2.1 Identidades

| Identidad | Dónde | Inicio de sesión | 2FA |
|---|---|---|---|
| Superadmin y personal de plataforma | `platform_users` | Correo y contraseña | Obligatorio |
| Propietario y administrador | `identities` + `memberships` (tenant) | Correo y contraseña | Obligatorio (P-17) |
| Gerente y otros con acceso de oficina | `identities` + `memberships` | Correo y contraseña | Opcional (recomendado) |
| Mesero, cajero, cocina | `memberships` (puede no tener `identity_id`) | **PIN** en terminal vinculada | No (el dispositivo ya está vinculado) |

`platform_users` e `identities` son tablas distintas: una persona que sea superadmin y empleado tiene dos cuentas. `identities` guarda **solo credenciales**; los datos personales viven en `employee_profiles` de cada tenant (MODELO_MULTI_TENANT §9.1). El rol de aplicación no puede leer `identities`.

### 2.2 Contraseñas

- Mínimo 12 caracteres para roles altos y 10 para el resto; sin reglas de composición arbitrarias; se rechazan contraseñas comunes o filtradas.
- Almacenamiento con Argon2id.
- Recuperación por enlace de un solo uso, vence en 30 minutos, invalida sesiones anteriores. La respuesta es idéntica exista o no la cuenta.
- Invitación de empleados: enlace de un solo uso con vencimiento; el empleado define su contraseña o PIN.

### 2.3 PIN de terminal (política única, P-26)

| Regla | Valor |
|---|---|
| Longitud | 4 a 6 dígitos (configurable por tenant; propuesta 4) |
| Almacenamiento | Hash con sal por membresía (Argon2id); el PIN es **por tenant**, no por identidad |
| Alcance | Solo válido en terminales vinculadas del tenant |
| Contador A: usuario en una terminal | **3 fallos consecutivos** bloquean a ese usuario **en esa terminal** durante 5 minutos (se duplica en cada bloqueo repetido hasta 30 minutos). La terminal sigue disponible para los demás |
| Contador B: usuario en todas las terminales | **10 fallos en una hora** bloquean al usuario hasta que un administrador lo desbloquee o restablezca el PIN; se notifica |
| Contador C: terminal | **20 fallos en 10 minutos** (de cualquier usuario) bloquean la terminal 5 minutos y se notifica al encargado. Evita que alguien pruebe PIN de varias personas |
| Éxito | Reinicia el contador A de ese usuario en esa terminal |
| PIN de supervisor | Es el mismo PIN personal, pero la operación exige el permiso `*.authorize` y se verifica en el servidor. Los fallos al autorizar cuentan en A, B y C y además se registran con la operación solicitada |
| Auditoría | Todo bloqueo y desbloqueo queda en `audit_log` |

Esta política sustituye a las descripciones anteriores (bloqueo de terminal en esta sección y bloqueo de usuario en FLUJOS F7).

### 2.5 Inicio de sesión y selección de tenant

El flujo, las funciones `auth.*`, su propietario (`restoos_auth`), sus privilegios mínimos y las medidas contra la enumeración de cuentas y restaurantes están en MODELO_MULTI_TENANT §5.0. Reglas de seguridad:

1. La sesión tiene dos etapas: **previa al tenant** (solo `identity_id`; no puede consultar nada de negocio) y **de tenant** (`tenant_id` + `membership_id`, establecida solo si `auth.resolve_membership` confirma la pertenencia).
2. En **cada petición**, antes de cualquier consulta de negocio, el servidor fija el contexto desde la sesión y **revalida** la membresía, el tenant y la sucursal con RLS activa.
3. El `identity_id` y el `membership_id` que usan las funciones **salen de la sesión del servidor**, nunca de parámetros del cliente.
4. Las respuestas de inicio de sesión no distinguen entre cuenta inexistente, contraseña errónea y cuenta bloqueada.

### 2.4 Sesiones (P-01)

| Aspecto | Valor |
|---|---|
| Almacenamiento | Servidor (Redis) con identificador opaco |
| Cookie | `__Host-` prefijada, `HttpOnly`, `Secure`, `SameSite=Lax` |
| CSRF | Token por sesión en cabecera para métodos que modifican datos |
| Vigencia (oficina) | Inactividad 30 min, máximo 12 h |
| Vigencia (terminal de sala) | Inactividad configurable (por defecto 15 min, se desbloquea con PIN), turno máximo 14 h |
| Dispositivos vinculados | Registro por terminal con nombre, última actividad y revocación |
| Revocación | Al cambiar contraseña, rol, sucursales o estado del usuario; al desactivar un empleado; cierra también sus WebSockets |
| Concurrencia | Un usuario puede tener varias sesiones; el administrador ve y revoca |
| Alcance | Una sesión pertenece a **una membresía** (un tenant); trabajar en otro restaurante abre otra sesión con sus propios permisos |

## 3. Autorización

### 3.1 Modelo

- Permiso = `modulo.recurso.accion` (por ejemplo `orders.order.cancel`, `cash.session.close`, `inventory.stock.adjust`).
- Rol = conjunto de permisos del tenant. Roles base predefinidos (copiables y editables) más roles personalizados.
- Asignación = `membership_branch_roles(membership, branch, role)`. Un usuario puede tener roles distintos por sucursal; `all_branches` solo para propietario.
- Permisos especiales (autorización con PIN, ver costos, ver ganancias, etc.) se listan en MATRIZ_ROLES_PERMISOS §4.
- Resolución: los permisos efectivos se calculan por (usuario, sucursal) y se cachean con invalidación inmediata al cambiar roles.

### 3.2 Aplicación

| Capa | Control |
|---|---|
| API | Clase de permiso en cada vista; denegar por defecto; prueba que enumera rutas sin permiso declarado y falla |
| Datos | RLS por tenant; filtro por sucursal en los *selectors* |
| WebSocket | Autorización por canal y sucursal |
| Interfaz | Oculta lo no permitido, **solo como ayuda**: la verificación real es del servidor |
| Módulos del plan | Un endpoint de módulo no contratado responde `403 module_not_enabled` |
| Suscripción | En `restricted` las operaciones de venta responden `402` (RN-SUB) |

### 3.3 Operaciones críticas

Requieren permiso, motivo y registro: anular producto o pedido, descuentos sobre el tope, cortesías, reabrir cuenta, reembolsos, modificar precios, ajustar inventario, cerrar caja con diferencia, cambiar permisos. Cuando el solicitante carece del permiso `*.authorize`, otro usuario que lo tenga la **autoriza con su PIN** y quedan ambos identificados. Si el único supervisor es quien solicita, rige SoD-1: no se autoaprueba salvo la política opcional de bajo importe (O-19); la alternativa es la aprobación remota de otra persona (MATRIZ_ROLES_PERMISOS SoD-12, P-25).

## 4. Aislamiento

Descrito en MODELO_MULTI_TENANT. Resumen de los controles de seguridad:

- RLS forzada en todas las tablas de negocio; roles de base de datos separados; el rol de aplicación no puede leer tablas de plataforma.
- Sin consultas `unscoped` en apps de tenant (verificación estática).
- Claves de caché y de Redis con prefijo de tenant.
- Archivos: ruta con `tenant_id`; descarga por enlace firmado de corta duración tras validar permiso.

## 5. API y entrada de datos

| Control | Detalle |
|---|---|
| Validación | Serializers con tipos estrictos, longitudes, rangos, listas permitidas; las cantidades, precios y descuentos se recalculan en el servidor |
| Cálculos | El servidor calcula totales; el cliente nunca envía el total como dato confiable |
| Subida de archivos | Lista de tipos permitidos (imágenes y PDF), tamaño máximo, nombre regenerado, análisis de tipo real |
| Cabeceras | HSTS, `X-Content-Type-Options`, `Referrer-Policy`, CSP restrictiva, `frame-ancestors 'none'` |
| CORS | Lista explícita de orígenes; credenciales solo para el origen de la aplicación |
| Límites | Por IP (público), por usuario y por token QR; ráfagas toleradas en horas pico; respuesta `429` con `Retry-After` |
| Enumeración | Mensajes de error genéricos en acceso y recuperación; sin diferencias de tiempo medibles |
| Registro de errores | Sin cuerpos con datos sensibles; `request_id` para trazar |

## 6. Datos y cifrado

| Dato | Tratamiento |
|---|---|
| En tránsito | TLS en todos los extremos, incluido WSS |
| En reposo | Cifrado de disco y de copias de seguridad por el proveedor (O-01) |
| Contraseñas y PIN | Hash Argon2id |
| Tokens de recuperación e invitación | Se guardan solo como hash |
| Datos personales de clientes | Mínimos necesarios; consentimiento de comunicación guardado con fecha y origen; exportación y eliminación bajo solicitud (O-04) |
| Números de tarjeta | **No se almacenan**: el sistema registra solo el método y la referencia del pago manual |
| Secretos | Variables de entorno o gestor de secretos; rotación documentada; nunca en el repositorio |

## 7. Operación segura

- Dependencias revisadas en CI; versiones fijadas; actualizaciones de seguridad priorizadas.
- Contenedores sin privilegios; imágenes mínimas.
- Separación de entornos; datos de prueba anonimizados.
- Principio de mínimo privilegio para cuentas de operación y de base de datos.
- Registro de acceso del personal de plataforma a producción.

## 8. Auditoría (A-14, P-10)

### 8.1 Qué se registra

| Categoría | Eventos |
|---|---|
| Acceso | Inicio y cierre de sesión, fallos, bloqueos, vinculación de dispositivos, cambio de contraseña/PIN |
| Usuarios y permisos | Creación, desactivación, cambio de rol o sucursal |
| Dinero | Pagos, anulaciones, reembolsos, descuentos, cortesías, propinas, movimientos de caja, apertura y cierre de caja (con diferencias) |
| Pedidos | Cancelación de producto o pedido, modificaciones después de enviar a cocina, reapertura de cuenta |
| Catálogo | Cambio de precios, disponibilidad y recetas |
| Inventario | Ajustes, mermas, transferencias, recepciones |
| Configuración | Cambios de configuración, métodos de pago, impresoras, módulos |
| Plataforma | Alta, edición y suspensión de tenants, cambios de plan, registro y anulación de pagos de suscripción, sesiones de soporte |

### 8.2 Estructura del registro

`audit_log(id, tenant_id, branch_id, occurred_at, actor_membership_id, actor_type, actor_name_snapshot, terminal_id, ip, action, entity_type, entity_id, changes, reason, authorized_by_membership_id, request_id, result)`

`changes` reemplaza a los antiguos `before`/`after` completos: guarda **solo los campos que cambiaron**, en la forma `{campo: [antes, después]}` y únicamente de la lista permitida de la entidad (§8.5).

### 8.3 Garantías reales y límites

| Garantía implementada | Cómo |
|---|---|
| No se edita ni elimina desde la aplicación | El rol `restoos_app` solo tiene `INSERT` y `SELECT` sobre `audit_log`; trigger que rechaza `UPDATE` y `DELETE` |
| Atribución | Cada registro lleva usuario, terminal, hora del servidor y `request_id` |
| Consulta con RLS | Cada tenant ve solo su bitácora |

| Lo que **no** se afirma | Razón |
|---|---|
| Inmutabilidad criptográfica, cadena de hashes, firma digital o sellado de tiempo de terceros | No está diseñado ni implementado. Quien administre la base de datos con privilegios altos podría alterar registros. Si el negocio lo exige, se estudiará una cadena de hashes con anclaje externo como una fase posterior (O-04) |

El campo "ID de evento" visible en la bitácora es un identificador, no una huella criptográfica.

### 8.4 Tablas financieras

Pagos, comprobantes, reembolsos, movimientos de caja, movimientos de stock y registros de auditoría **no se borran ni se editan**. Una corrección es un registro nuevo que referencia al anterior (RN-GEN-3).

### 8.5 Qué puede contener `changes`

| Regla | Detalle |
|---|---|
| Lista permitida por entidad | Cada modelo auditable declara `AUDIT_FIELDS`; solo esos campos se registran. Un campo no declarado **no se audita** (por defecto, ninguno) |
| Nunca se registran | `password_hash`, `pin_hash`, secretos 2FA, tokens (sesión, invitación, QR, recuperación), identificadores de sesión, números de tarjeta, contenido de adjuntos, claves de integración |
| Datos personales | Solo identificadores y un nombre instantáneo cuando es necesario para entender el evento; teléfonos y documentos se enmascaran (`****1234`) |
| Cambios sensibles | Un cambio de PIN o contraseña registra **que ocurrió** (`pin_changed`), no su valor ni su hash |
| Tamaño | Máximo 8 KB por registro; se trunca con marca |
| Defensa adicional | Un filtro por patrones (`*password*`, `*pin*`, `*secret*`, `*token*`, `*key*`) elimina cualquier campo que se haya colado |
| Prueba | Para cada modelo con campos sensibles, una prueba modifica esos campos y verifica que el registro no los contiene; otra serializa todos los modelos y busca patrones |

### 8.6 Cómo se garantiza "sin modificación"

La clasificación completa de tablas está en **MODELO_DATOS §16**. Mecanismos combinados:

| Capa | Mecanismo |
|---|---|
| Privilegios | `REVOKE UPDATE, DELETE` al rol de aplicación en tablas de solo inserción; `GRANT UPDATE (columnas)` en tablas de transición controlada |
| Triggers | `BEFORE UPDATE OR DELETE` que lanza una excepción en tablas de solo inserción (también protege frente a un rol con privilegios por error). En transición controlada, un trigger compara `OLD` y `NEW` contra una tabla de transiciones permitidas |
| RLS por comando | Sin política `UPDATE`/`DELETE` en tablas de solo inserción |
| Django | Clase base `AppendOnlyModel`: `save()` sobre un registro existente y `delete()` lanzan excepción; *queryset* sin `update()`, `delete()` ni `bulk_update()`; administración de solo lectura |
| Pruebas | Con el rol `restoos_app`, ejecutar `UPDATE`/`DELETE` en SQL puro sobre cada tabla de solo inserción y comprobar el error |
| Limpieza legítima | Solo mediante funciones del rol `restoos_maintenance` sobre tablas definidas (claves de idempotencia, outbox vencido) |

**Límite honesto:** un administrador con privilegios de superusuario o `restoos_breakglass` puede alterar datos. No hay cadena de hashes ni sellado externo (A-14). El uso de esos roles se registra en el servidor de base de datos (O-23).

## 9. Retención, exportación y derechos de datos

| Tema | Regla |
|---|---|
| Vencimiento de suscripción | No elimina nada (A-08) |
| Exportación por el propietario | Siempre disponible, incluso en `restricted`, `suspended` y `cancelled` durante un periodo de exportación; archivo generado en segundo plano, descarga con enlace temporal |
| Formato | CSV o Excel por entidad (ventas, clientes, inventario, gastos, auditoría) y PDF para cierres |
| Retención de datos operativos y de auditoría | **Por definir (O-04)**. Mientras no se decida, se conservan |
| Cancelación del contrato | Periodo de exportación configurable; luego, la política de O-04 |
| Datos de clientes finales | Solicitud de acceso, corrección o eliminación atendida por el tenant; los pedidos históricos conservan solo lo necesario sin identificar |
| Respaldos | Cifrados; prueba de restauración periódica; RPO ≤ 15 min y RTO ≤ 4 h (objetivos internos, ARQUITECTURA §14) |

## 10. Sesión de soporte (O-11, P-22)

El diseño de la pantalla de clientes incluye un botón "Entrar como soporte". Hasta que se apruebe, se mantiene en el diseño pero **desactivado**. La propuesta revisada **no usa ningún privilegio de plataforma sobre los datos**:

1. Solo para usuarios de plataforma con permiso `platform.support.impersonate`.
2. Se crea un `support_grant(tenant_id, platform_user_id, reason, ticket_id, expires_at, approved_by_tenant)`; el propietario del tenant puede aprobarlo previamente (configurable) y ve la lista de accesos.
3. La aplicación abre una **sesión de tenant de solo lectura**: rol `restoos_app`, contexto de **un único tenant**, transacciones `READ ONLY`, sin acceso a PIN ni contraseñas, duración máxima de 1 hora; el contexto no puede cambiarse dentro de la sesión.
4. Cada pantalla vista y cada consulta relevante quedan en `platform_audit_log` y en el `audit_log` del tenant.
5. Los datos personales se muestran enmascarados por defecto (teléfono, documento), salvo que el motivo exija verlos.

## 11. Pruebas de seguridad

| Prueba | Frecuencia |
|---|---|
| Suite de aislamiento ISO-01…ISO-29 | Cada cambio (CI) |
| Pruebas de permisos: cada rol × cada endpoint (matriz generada) | Cada cambio |
| Pruebas de idempotencia y concurrencia | Cada cambio |
| Pruebas de sesión: revocación, expiración, fijación de sesión | Cada versión |
| SAST y análisis de dependencias | Cada cambio |
| DAST (ZAP) en staging | Cada versión |
| Revisión de CSP y cabeceras | Cada versión |
| Pruebas de manipulación de WebSocket (tenant, grupo, mensaje fuera de formato) | Cada versión |
| Revisión manual de seguridad antes del piloto | Fase 8 |

## 12. Respuesta a incidentes

1. Detección: alertas de errores, accesos anómalos y cruces entre tenants.
2. Contención: revocar sesiones, suspender el tenant o el módulo, rotar secretos.
3. Comunicación: avisar al propietario afectado con la información disponible.
4. Evidencia: conservar `audit_log`, logs y `request_id`.
5. Posincidente: análisis de causa y prueba nueva que lo reproduzca (se añade a la suite).

## 13. Requisitos de seguridad verificables

| ID | Requisito | Verificación |
|---|---|---|
| SEG-01 | Ninguna petición sin contexto de tenant devuelve datos de negocio | ISO-03 |
| SEG-02 | Ningún endpoint devuelve datos de otro tenant | ISO-06 |
| SEG-03 | Una suscripción vencida nunca elimina datos | RN-SUB-8, pruebas de ciclo de vida |
| SEG-04 | Toda operación crítica queda en `audit_log` con usuario y motivo | Pruebas de servicios |
| SEG-05 | Los registros financieros no admiten `UPDATE` ni `DELETE` desde `restoos_app` | Prueba de privilegios |
| SEG-06 | PIN: el tercer fallo consecutivo bloquea al usuario en esa terminal; el décimo en una hora lo bloquea en todas; el vigésimo en 10 minutos bloquea la terminal | Prueba de autenticación |
| SEG-11 | `restoos_platform` no tiene ningún privilegio sobre tablas de negocio | ISO-16 |
| SEG-12 | `restoos_app` no lee `identities` ni datos personales de otros tenants | ISO-20 |
| SEG-13 | `audit_log` no contiene contraseñas, PIN, secretos ni tokens | Prueba de §8.5 |
| SEG-14 | Ningún rol de aplicación tiene `BYPASSRLS` | ISO-22 |
| SEG-15 | Las tablas de solo inserción rechazan `UPDATE` y `DELETE` incluso al propietario de la tabla | Pruebas de §8.6 |
| SEG-16 | Todo endpoint de escritura declara su clase de operación (`read`, `export`, `settle`, `admin`, `create`) | Prueba de catálogo de endpoints |
| SEG-17 | Ninguna consulta a tablas tenant ocurre antes de fijar el contexto; la membresía se revalida en cada petición | ISO-27 |
| SEG-18 | El inicio de sesión no permite enumerar cuentas ni restaurantes | ISO-28 |
| SEG-19 | `restoos_auth` no tiene privilegios sobre tablas tenant | ISO-29 |
| SEG-20 | `restoos_provisioner` solo tiene los privilegios de su lista permitida | ISO-23 |
| SEG-07 | Cambiar el rol de un usuario cierra o restringe su WebSocket inmediatamente | TIEMPO_REAL §8 |
| SEG-08 | El cliente no puede fijar tenant, total, precio ni descuento | Pruebas de API |
| SEG-09 | Un token QR alterado o vencido se rechaza | ISO-14 |
| SEG-10 | No se almacenan números de tarjeta | Revisión de esquema |
