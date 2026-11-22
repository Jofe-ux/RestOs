# Normalización de interfaces

Registro de los cambios aplicados a las 50 pantallas para alinearlas con las decisiones aprobadas (A-01…A-15). Sustituye la sección de contradicciones de `INTERFACES_AUDITORIA.md`.

- **Antes de normalizar** se guardó una copia íntegra de las pantallas en `stitch_respaldo_previo_a_normalizacion/` (incluye los diseños originales de Stitch tal como llegaron).
- **No se eliminó ninguna pantalla.** Se modificaron 37 de las 42 originales; 5 no necesitaron cambios (3 de menú QR y 2 de toma de comanda). Las 8 pantallas nuevas ya nacieron normalizadas (a su generación se aplicó el mismo shell).
- El método fue de **sustitución de texto y de shell**, conservando estructuras, componentes y estilos. Solo se reconstruyeron las 5 pantallas de cuenta suspendida, porque su flujo (pasarela y desconexión de terminales) contradecía A-05 y A-08.
- Todas las cifras de las pantallas son datos de ejemplo.

## 1. Cambios por decisión

| Decisión | Qué se cambió | Dónde |
|---|---|---|
| **Fiscalidad** (A-06): solo comprobante interno | Se retiró SIAT, CUF/CUFD, "Facturación electrónica", certificados, "Transmitir a SIAT", "Factura fiscal electrónica emitida", XML/PDF fiscal. Etiquetas pasaron a "Comprobante interno". El campo de régimen tributario se reemplazó por "Tipo de documento al cobrar". El Z es un reporte interno. Las opciones de cobro son "Comprobante con NIT/CI" y "Comprobante simple". Las líneas IVA se rotularon "estimado" | Configuración, POS (3), cierre de caja, compras (recepción), reportes financieros, gastos, auditoría, superadmin (clientes, onboarding, planes) |
| **Pagos SaaS manuales** (A-05) | Se retiró Stripe, PayPal, "Pasarela de Pago Express", tarjeta corporativa, webhook interbancario y cobro automático. Los cobros se reportan y verifica el superadmin | Superadmin dashboard y clientes; las 5 pantallas de cuenta suspendida |
| **Infraestructura** (A-09) | Se retiró Virginia / US-East, shards, clusters, AWS/Cloudflare, SLA 99,9x %. Quedó "Región: por definir" | Superadmin dashboard, onboarding, clientes, planes |
| **Multi-tenant** (A-01) | Se retiró "aislamiento de esquema", `schema_*`, "multi-schema sharding", "Esquema aislado". Ahora: "base compartida con RLS" y `tenant_id` | Onboarding, clientes superadmin, escandallo, textos dinámicos del asistente |
| **Gracia** (A-08) | Se eliminaron los "5 días de gracia reglamentarios" y la desconexión de terminales. El modo restringido conserva lectura, exportación, cierre de caja y resolución de órdenes. Gracia por defecto 7 días, configurable | Cuenta suspendida (5), vencimientos y cobranza (#5) |
| **Planes** (A-12) | Starter, Growth, Enterprise, Pro, etc. → Básico, Profesional, Empresarial. Precios de planes y add-ons → "A definir" o "Precio configurable". Se retiró "Facturación electrónica" como característica de Enterprise | Editor de planes, onboarding, clientes y dashboard superadmin |
| **Integraciones** (A-13) | PedidosYa, Uber Eats, Rappi → "Canal externo (futuro)" o "no conectado"; WhatsApp Bot, SMS (Twilio), Google Reserve, ERP por webhook, API/Webhooks → "funcionalidad futura" | Delivery, menú admin, impresoras, cierre de caja, notificaciones, reservas, planes |
| **Auditoría** (A-14) | Se retiró "Registro criptográfico inmutable", "SHA-256", "cadena de bloques", "árbol Merkle", "cumplimiento SOC2", "ledger forense", "test de integridad forense". Quedó "Registro de auditoría", "ID de evento", "Solo lectura" | Auditoría, notificaciones, cierre de caja |
| **Shell único** (A-11) | Aside y cabecera reemplazados en 25 pantallas del restaurante por un único shell con menú agrupado, marca "RestoOS · Panel del restaurante" y versión "Diseño v0.1". Se añadieron las entradas Apertura de Caja, Autorizaciones, Configuración General y Mi Suscripción | Todas las pantallas de escritorio del restaurante |
| **Shell de superadmin** | Un solo shell oscuro con menú agrupado (SaaS Metrics, Restaurantes & Tenants, Configuración SaaS) | 5 pantallas de superadmin |
| **Moneda** (A-04) | Importes del CRM de clientes pasaron de USD a Bs; el umbral de merma de notificaciones ya no usa USD. El tenant opera en BOB | CRM, notificaciones |

## 2. Reconstrucción de las 5 pantallas de cuenta suspendida

| Carpeta (sin cambio de nombre) | Nuevo contenido |
|---|---|
| `cuenta_suspendida_por_mora_portal_de_pago_restoos` | Estado restringido, qué puede hacer el usuario, cronología (aviso, vencimiento, fin de gracia), detalle del periodo, datos para pago manual y formulario de reporte, extensión de gracia, preguntas frecuentes |
| `cuenta_suspendida_pago_qr_simple_restoos` | Igual, con pestaña "QR bancario" (el QR lo carga la plataforma) y aviso de que el pago debe reportarse |
| `cuenta_suspendida_pago_qr_en_proceso_de_confirmaci_n_restoos` | "Pago en verificación": reportado → verificación manual → reactivación |
| `cuenta_suspendida_pago_qr_confirmado_reactivaci_n_inmediata_restoos` | "Pago verificado" con recibo interno de suscripción (no fiscal) y vigencia |
| `cuenta_suspendida_flujo_de_pago_exitoso_y_desbloqueo_restoos` | "Servicio reactivado": estado de POS, KDS, base de datos y caja |

## 3. Elementos que siguen en los diseños y requieren decisión o ajuste posterior

| Elemento | Pantallas | Estado |
|---|---|---|
| Sugerencias o textos de "IA" (inventario, compras, finanzas) | #39–#42, #44 | Fuera de alcance (O-16); implementar como reglas simples o quitar |
| Contacto por WhatsApp como dato (teléfono del cliente o proveedor) | Reservas, compras, CRM, delivery | Se mantiene como **dato de contacto**; no implica integración |
| Bot de reservas por WhatsApp y campañas WhatsApp/SMS | Reservas, CRM | Futuro; la pantalla muestra el elemento pero no debe implementarse |
| Botón "Forzar Flush Redis" y controles operativos de infraestructura | Superadmin clientes y dashboard | Fuera del alcance del producto; no implementar |
| "Entrar como soporte" | Superadmin clientes | Pendiente O-11 |
| "Conciliación automatizada contra lotes bancarios" | Cierre de caja | Debe tratarse como captura manual del declarado |
| Canales externos en delivery (marcados "futuro") | Delivery | La pantalla conserva su estructura; implementar solo canales propios |
| Datos de proveedores con certificaciones sanitarias (SENASAG) | Compras | Campo libre del proveedor, no integración |
| Tipos de cambio y montos en USD en pantallas de plataforma | Planes, vencimientos | Ejemplos; la moneda de cobro es configurable por suscripción |
| Mensaje "Sincronizado/Comprobante interno" junto a "En línea" en algunos estados | POS, cierre | Revisar texto al implementar |

## 4. Verificación realizada

- Búsqueda de términos prohibidos (SIAT, CUF, Stripe, PayPal, Virginia, US-East, esquema/schema, Shard, SHA-256, inmutable, criptográf, Merkle, SOC2, Growth, Starter, Enterprise como plan, PedidosYa, Rappi, Uber Eats, Twilio) sobre el texto visible y atributos de las 50 pantallas. Lo que queda son menciones intencionales: "integración fiscal (futuro)", "canal externo (futuro)", comprobante "no fiscal", y el campo IVA estimado.
- Revisión visual en el navegador de 17 pantallas representativas (shell, superadmin, POS, KDS, planes, auditoría, delivery, editor de mesas, onboarding y las pantallas nuevas). Las demás **no se revisaron visualmente** tras la sustitución; se recomienda revisarlas antes de implementarlas (columna "Estado" de INVENTARIO_PANTALLAS).
- No se generaron imágenes `screen.png` para las 8 pantallas nuevas ni para las 5 reconstruidas; las imágenes de las 37 pantallas modificadas **ya no coinciden** con su HTML (conservan el aspecto previo).

## 5. Correcciones posteriores (auditoría técnica, 2026-11-22)

| Pantalla | Cambio | Motivo |
|---|---|---|
| #12 Acceso | "Tras 3 intentos fallidos tu usuario se bloquea 5 minutos en esta terminal" | Política única de PIN (P-26) |
| #34 Conectividad | "Aceptada por el servidor" en lugar de "Recibido en cocina"; el mensaje de la cola aclara que la cocina no la ve hasta la aceptación | Nunca mostrar como confirmado lo que el servidor no aceptó (RN-OFF-7) |

Pendientes de revisión visual al implementar: la pantalla de cierre de caja (#32) debe mostrar el conteo por denominación y la fórmula de RN-CAJ-4; la de cobro (#29) debe distinguir importe, propina, entregado y cambio; el detalle de comanda (#27) debe mostrar la marca "cobrada · entrega pendiente".
