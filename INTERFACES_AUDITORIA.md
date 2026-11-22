# Auditoría de interfaces (Stitch) — RestoOS

> **Documento histórico.** Las contradicciones listadas en la sección 2 ya se corrigieron. Ver `docs/NORMALIZACION_INTERFACES.md` (cambios aplicados) y `docs/INVENTARIO_PANTALLAS.md` (clasificación vigente de las 50 pantallas).


Fecha: 2026-11-21. Alcance: carpeta `stitch_saas_restaurant_management_platform_ux_ui/`.
Referencia visual: `culinary_operations/DESIGN.md`. El nombre RestoOS es provisional.

## 1. Inventario

42 pantallas de Stitch + 8 pantallas nuevas diseñadas en esta revisión = **50 pantallas**.

### Cobertura de las 11 pantallas pendientes de la decisión 9

| Pendiente | Estado | Carpeta |
|---|---|---|
| Administración de menú y productos | Existe | `administraci_n_de_men_productos_restoos` |
| Categorías, variantes y modificadores | Existe, integrado en menú (panel lateral y chips de categoría) | ídem |
| Editor visual de mesas y salones | Existe | `editor_visual_de_sal_n_mesas_restoos` |
| Planes y suscripciones (superadmin) | Existe | `editor_de_planes_suscripciones_restoos_superadmin` |
| Vencimiento y suspensión (lado tenant) | Existe, 5 variantes | `cuenta_suspendida_*` |
| Vencimiento y cobranza (lado superadmin) | **Faltaba, diseñada** | `superadmin_vencimientos_cobranza_restoos` |
| Bitácora de auditoría | Existe | `bit_cora_de_auditor_a_trazabilidad_restoos` |
| Gastos | Existe | `gastos_operativos_facturas_restoos` |
| Clientes y fidelización | Existe | `clientes_crm_fidelizaci_n_restoos` |
| Delivery y para llevar | Existe | `delivery_para_llevar_restoos` |
| Centro de notificaciones | Existe | `centro_de_notificaciones_alertas_restoos` |
| Impresoras | Existe | `centro_de_impresoras_estaciones_de_comanda_restoos` |

### Pantallas nuevas (gaps detectados por las decisiones aprobadas)

| Prioridad | Pantalla | Carpeta | Motivo |
|---|---|---|---|
| P0 | Acceso: correo + 2FA, PIN de terminal, recuperar contraseña | `acceso_login_pin_restoos` | Sin login no hay autenticación ni PIN (RBAC lo asume) |
| P0 | Apertura de caja y turno (conteo por denominación) | `apertura_de_caja_turno_restoos` | Solo existía el cierre Z/X |
| P0 | Vencimientos y cobranza (superadmin, pago manual, política de gracia) | `superadmin_vencimientos_cobranza_restoos` | Decisiones 3 y 6; el menú del superadmin ya enlazaba `vencimientos-cobranza` |
| P1 | Mi suscripción (plan, uso vs. límites, módulos, pagos) | `mi_suscripcion_plan_uso_restoos` | Vista del tenant del estado de su suscripción |
| P1 | Autorizaciones y anulaciones con PIN de supervisor | `autorizacion_supervisor_anulaciones_restoos` | RBAC: anular, descuentos, reembolsos y reabrir cuenta requieren autorización |
| P1 | Configuración inicial del restaurante (asistente) | `onboarding_configuracion_inicial_restoos` | El onboarding existente es del superadmin; falta el del restaurante |
| P1 | Conectividad limitada y PWA | `conectividad_offline_pwa_restoos` | Requisito de modo offline controlado e instalación PWA |
| P1 | Mesero: Mi turno | `mesero_mi_turno_perfil_restoos` | La barra inferior móvil ya enlazaba `perfil-y-turno` |

### Aún sin diseñar (P2)

- Superadmin: Licencias y add-ons, Logs y auditoría global, Métricas MRR/ARR, Soporte y tickets (el menú ya los enlaza; sin pantalla).
- Reserva pública web (fase 6).
- Transferencia de stock entre almacenes o sucursales y flujo de devoluciones/reembolsos de cliente.
- Perfil y preferencias de usuario en escritorio (idioma, 2FA).

## 2. Contradicciones entre diseños y decisiones aprobadas

Los diseños existentes **no se modificaron**. Cada punto requiere decidir si se ajusta la pantalla o la decisión.

| # | Hallazgo | Pantallas | Decisión vigente |
|---|---|---|---|
| 1 | Menciones a **SIAT** (certificado fiscal, "transmitir Z a SIAT", código de sistema, "facturación en línea") en 10 pantallas | cierre de caja, cobro POS, configuración, auditoría, compras recepción, superadmin clientes, suspendida (3) | MVP solo con **comprobante interno**; SIAT es módulo futuro |
| 2 | **Stripe / tarjeta / PayPal B2B / "Pasarela de Pago Express"** | superadmin dashboard y clientes, portal de mora | Pagos SaaS **manuales**, sin pasarela hasta evaluar |
| 3 | **Virginia / US-East** como región | superadmin dashboard y onboarding | Región no definida; evaluar São Paulo |
| 4 | "Aislamiento de **esquema** PostgreSQL por tenant" | onboarding y clientes superadmin, escandallo | Base compartida con `tenant_id` y RLS |
| 5 | Periodo de gracia de **5 días** y mora de 15 días | cuenta suspendida | Gracia configurable, por defecto **7 días** |
| 6 | Nombres y precios de plan distintos (Starter Food Truck / Growth / Enterprise; USD 49/129/299) | editor de planes, portal de mora | Estructura Básico / Profesional / Empresarial editable; precios no definitivos |
| 7 | Plan Enterprise incluye "Facturación electrónica computarizada" | editor de planes | Fiscal electrónico es integración futura por país |
| 8 | Canal **PedidosYa** como conectado | administración de menú | Integraciones de delivery de terceros: fases posteriores |
| 9 | "Registro criptográfico inmutable / SHA-256" y "Cert. Fiscal" | auditoría | Alcance a confirmar; la auditoría exige no borrar, no necesariamente cadena de hashes |
| 10 | Marcas de versión y producto inconsistentes ("Enterprise Suite", v4.2 / v4.8, "SaaS Sincronizado") | varias | Unificar en la librería de componentes |
| 11 | Dos navegaciones del restaurante: las pantallas antiguas usan menú corto; las nuevas, menú agrupado | todas | Adoptar el menú agrupado (el de `gastos`) como canónico |
| 12 | Sin `screen.png` | `gesti_n_de_usuarios_roles_rbac_restoos`, `dashboard_administrativo_servicio_activo_restaurado_restoos`; también las 8 nuevas | Generar capturas si se quieren en el repositorio |

## 3. Cambios al menú del restaurante (pantallas nuevas)

Se partió del menú agrupado de `gastos` y se añadieron tres entradas en "Finanzas & Config": **Apertura de Caja**, **Autorizaciones** y **Mi Suscripción**. Las pantallas existentes no incluyen estas entradas todavía.

## 4. Notas de implementación

- Las nuevas pantallas usan los mismos tokens Tailwind, tipografía Inter, Material Symbols y radios que `DESIGN.md`.
- Cifras monetarias: formato `Bs 1.500,00`, con `tabular-nums`.
- Estados: emerald = correcto, ámbar = atención/gracia, naranja = gracia avanzada, rojo = restringido/error.
- Interactividad mínima con JS embebido (conteo de caja, PIN, pestañas); es solo de demostración.
- Las pantallas se generaron con un script de plantilla para mantener el shell idéntico; el HTML final es independiente.
