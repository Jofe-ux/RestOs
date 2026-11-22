# Inventario de pantallas (50)

Carpeta de diseños: `stitch_saas_restaurant_management_platform_ux_ui/` (cada pantalla en su carpeta, archivo `code.html`).
Referencia visual: `culinary_operations/DESIGN.md`. Vigente a 2026-11-21.

**Leyenda**

- **Prioridad**: P0 = MVP (fases 1–4). P1 = fases 5 y 7 y mejoras de operación (después del MVP). P2 = fase 6 y posteriores; no se desarrollan ahora.
- **Estado de aprobación**:
  - `Referencia` = lista como guía de desarrollo, sin cambios pendientes conocidos.
  - `Referencia con ajustes` = sirve de guía, pero tiene elementos listados en la columna de ajustes que no deben implementarse tal cual.
  - `Nueva (pendiente de revisión)` = diseñada en la etapa anterior; falta revisión de negocio.
- Todas las cifras en pantalla (montos, nombres, fechas) son **datos de ejemplo**. Ningún precio de plan es definitivo.
- "Normalizada" significa que se aplicaron las decisiones de la etapa 1 (ver [NORMALIZACION_INTERFACES.md](NORMALIZACION_INTERFACES.md)).

## 1. Plataforma (Superadmin)

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 1 | `superadmin_dashboard_global_saas` | Plataforma / métricas | Superadmin | Escritorio | tenants, subscriptions, subscription_payments | P1 | Referencia con ajustes |
| 2 | `superadmin_gesti_n_de_restaurantes_clientes` | Plataforma / tenants | Superadmin | Escritorio | tenants, plans, subscriptions, audit | P0 | Referencia con ajustes |
| 3 | `superadmin_aprovisionamiento_onboarding_de_tenant` | Plataforma / alta de tenant | Superadmin | Escritorio | tenants, plans, módulos, usuarios | P0 | Referencia con ajustes |
| 4 | `editor_de_planes_suscripciones_restoos_superadmin` | Plataforma / planes | Superadmin | Escritorio | plans, plan_modules, límites | P0 | Referencia con ajustes |
| 5 | `superadmin_vencimientos_cobranza_restoos` | Plataforma / cobranza | Superadmin | Escritorio | subscriptions, subscription_payments, billing_policy | P0 | Nueva (pendiente de revisión) |

**Ajustes pendientes**

- #1: métricas de infraestructura (nodos, caché Redis) y MRR/ARR son demostrativas; MRR/ARR real depende de #5. Quitar controles operativos como "Flush Redis" salvo que se decidan.
- #2: botón "Entrar como soporte" (suplantación) requiere decisión en SEGURIDAD §10. "Trial 14 días" es ejemplo: la duración es configurable.
- #3: el paso de módulos y los add-ons muestran "Precio configurable". Debe leer el catálogo de `modules`.
- #4: precios en "A definir"; filas de plan y add-ons configurables. Mostrar siempre los tres nombres iniciales (Básico, Profesional, Empresarial).

## 2. Suscripción del tenant (restricción y reactivación)

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 6 | `cuenta_suspendida_por_mora_portal_de_pago_restoos` | Suscripción / restringido | Propietario, Administrador | Escritorio, tablet | subscriptions, billing_policy, payment_reports | P0 | Nueva (pendiente de revisión) |
| 7 | `cuenta_suspendida_pago_qr_simple_restoos` | Suscripción / pago por QR bancario | Propietario, Administrador | Escritorio, tablet | ídem | P1 | Nueva (pendiente de revisión) |
| 8 | `cuenta_suspendida_pago_qr_en_proceso_de_confirmaci_n_restoos` | Suscripción / pago en verificación | Propietario, Administrador | Escritorio, tablet | ídem | P0 | Nueva (pendiente de revisión) |
| 9 | `cuenta_suspendida_pago_qr_confirmado_reactivaci_n_inmediata_restoos` | Suscripción / pago verificado | Propietario, Administrador | Escritorio, tablet | ídem | P0 | Nueva (pendiente de revisión) |
| 10 | `cuenta_suspendida_flujo_de_pago_exitoso_y_desbloqueo_restoos` | Suscripción / servicio reactivado | Propietario, Administrador | Escritorio, tablet | ídem | P1 | Nueva (pendiente de revisión) |
| 11 | `mi_suscripcion_plan_uso_restoos` | Suscripción / consulta | Propietario, Administrador | Escritorio | subscriptions, plan_limits, usage | P1 | Nueva (pendiente de revisión) |

Las cinco primeras fueron **reconstruidas** porque el diseño original dependía de una pasarela (tarjeta, PayPal, webhook) y desconectaba terminales. El nuevo flujo es de pago manual verificado por RestoOS, con acceso restringido en modo lectura. Los nombres de carpeta se conservaron.

## 3. Núcleo del restaurante

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 12 | `acceso_login_pin_restoos` | Autenticación | Todo el personal | Escritorio, tablet, móvil | identities, memberships, devices, rbac | P0 | Nueva (pendiente de revisión) |
| 13 | `onboarding_configuracion_inicial_restoos` | Configuración inicial | Propietario | Escritorio, tablet | tenants, branches, settings | P0 | Nueva (pendiente de revisión) |
| 14 | `configuraci_n_general_sucursales_restoos` | Configuración / sucursales | Propietario, Administrador | Escritorio | branches, settings, business_hours | P0 | Referencia con ajustes |
| 15 | `gesti_n_de_usuarios_roles_rbac_restoos` | Usuarios y roles | Propietario, Administrador | Escritorio | memberships, employee_profiles, roles, permissions, membership_branch_roles | P0 | Referencia con ajustes |
| 16 | `bit_cora_de_auditor_a_trazabilidad_restoos` | Auditoría | Propietario, Auditor, Gerente | Escritorio | audit_log | P1 | Referencia con ajustes |

**Ajustes pendientes**

- #14: campos "Régimen" y código interno ahora son referenciales; el bloque de hardware POS/KDS debe enlazar con #34.
- #15: la pantalla muestra 5 roles; el sistema define 13 (MATRIZ_ROLES_PERMISOS). Añadir roles personalizados y restricción por sucursal.
- #16: se quitaron las menciones a cadena criptográfica. La retención de registros queda como política por definir (SEGURIDAD §9).

## 4. Menú y salón

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 17 | `administraci_n_de_men_productos_restoos` | Menú | Propietario, Administrador, Gerente | Escritorio, tablet | categories, products, variants, modifiers, availability | P0 | Referencia con ajustes |
| 18 | `editor_visual_de_sal_n_mesas_restoos` | Mesas / editor | Propietario, Administrador, Gerente | Escritorio, tablet | dining_areas, tables | P0 | Referencia |

**Ajustes pendientes**

- #17: el canal externo (precios para apps de delivery) está marcado "futuro"; precios por canal propio sí son P0. Columna de food cost depende de recetas (P1): mostrar vacío si no hay receta.

## 5. Operación en sala (mesero, KDS)

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 19 | `mesero_mapa_y_sal_n_de_mesas` | Mesas / mesero | Mesero | Móvil, tablet | tables, table_sessions, realtime | P0 | Referencia |
| 20 | `mesero_sal_n_con_mesa_04_libre_y_lista` | Mesas / estado de mesa | Mesero | Móvil, tablet | ídem | P0 | Referencia |
| 21 | `mesero_apertura_y_asignaci_n_de_mesa_04_4_pax` | Mesas / apertura | Mesero | Móvil, tablet | table_sessions (unicidad), orders | P0 | Referencia |
| 22 | `mesero_toma_r_pida_de_comanda` | Pedidos / comanda | Mesero | Móvil, tablet | products, modifiers, orders, stock availability | P0 | Referencia |
| 23 | `mesero_toma_r_pida_de_comanda_mesa_04` | Pedidos / comanda con ítems | Mesero | Móvil, tablet | ídem | P0 | Referencia |
| 24 | `mesero_mi_turno_perfil_restoos` | Turnos / perfil | Mesero | Móvil | shifts, users | P1 | Nueva (pendiente de revisión) |
| 25 | `cocina_kds_kitchen_display_system_restoos` | KDS | Cocina | Pantalla de cocina, tablet | kitchen_tickets, stations, realtime | P0 | Referencia |
| 26 | `cocina_kds_nueva_comanda_149_entrante_mesa_04_restoos` | KDS / comanda entrante | Cocina | Pantalla de cocina, tablet | ídem | P0 | Referencia |
| 27 | `detalle_de_comanda_activa_143_mesa_04_restoos` | Pedidos / detalle | Gerente, Cajero, Mesero | Escritorio, tablet | orders, order_items, payments | P0 | Referencia con ajustes |
| 34 | `conectividad_offline_pwa_restoos` | PWA / conectividad | Todo el personal operativo | Móvil, tablet | cola local, idempotencia, `RN-OFF` | P1 | Nueva (pendiente de revisión); corregir el texto "Recibido en cocina" por "Aceptada por el servidor" (ya aplicado) |

**Ajustes pendientes**

- #27: "Dividir cuenta" abre #29; verificar que el total pendiente nunca quede negativo.
- #25 y #26 muestran alergias y prioridad; son parte del requisito. "Despachar orden completa" debe habilitarse solo con todos los ítems en `ready`.
- El menú inferior móvil enlaza "Comandas" y "Pase Cocina": **no hay pantalla propia** (ver §10).

## 6. Caja y pagos

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 28 | `punto_de_venta_pos_caja_restoos` | POS | Cajero | Escritorio, tablet | orders, cash_sessions, payments | P0 | Referencia con ajustes |
| 29 | `cobro_en_pos_cierre_de_mesa_143_restoos` | POS / cobro | Cajero | Escritorio, tablet | payments, receipts, cash_sessions | P0 | Referencia con ajustes |
| 30 | `cobro_exitoso_mesa_04_liberada_dashboard_restoos` | POS / cobro exitoso | Cajero | Escritorio, tablet | ídem | P0 | Referencia con ajustes |
| 31 | `apertura_de_caja_turno_restoos` | Caja / apertura | Cajero | Escritorio, tablet | cash_registers, cash_sessions | P0 | Nueva (pendiente de revisión) |
| 32 | `cierre_de_caja_diario_reporte_z_x_restoos` | Caja / cierre | Cajero, Gerente | Escritorio | cash_sessions, cash_movements, payments | P0 | Referencia con ajustes |
| 33 | `autorizacion_supervisor_anulaciones_restoos` | Caja / autorizaciones | Gerente, Encargado, Administrador (solicita Cajero o Mesero) | Escritorio, tablet | orders, approvals, rbac, audit_log (motor en **fase 3**; aprobaciones financieras en fase 4) | P0 | Nueva (pendiente de revisión) |

**Ajustes pendientes**

- #28–30: el flujo de pagos por tarjeta y QR es **registro manual** (no verifica con el banco). Quitar cualquier texto que sugiera verificación automática. Las opciones de comprobante son "con NIT/CI" y "simple", ambos internos.
- #32: el bloque de conciliación contra lotes bancarios es solo entrada manual del declarado. "Delivery propio/Web" sustituye a plataformas externas.

## 7. Operación administrativa (dashboards, avisos, impresión)

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 35 | `dashboard_administrativo_restoos` | Dashboard | Propietario, Administrador, Gerente | Escritorio | reportes de ventas, orders | P1 | Referencia con ajustes |
| 36 | `dashboard_administrativo_servicio_activo_restaurado_restoos` | Dashboard / tras reactivación | Propietario, Administrador | Escritorio | subscriptions | P1 | Referencia con ajustes |
| 37 | `centro_de_notificaciones_alertas_restoos` | Notificaciones | Propietario, Administrador, Gerente | Escritorio | notifications, notification_rules | P1 | Referencia con ajustes |
| 38 | `centro_de_impresoras_estaciones_de_comanda_restoos` | Impresión | Administrador | Escritorio | printers, print_routes, stations | P1 | Referencia con ajustes |

**Ajustes pendientes**

- #35 y #36: "Curva de ventas por hora" usa datos de órdenes cerradas. Son casi iguales: unificar en un solo componente con banner de estado.
- #37: canales SMS, correo y push están **marcados como futuro** salvo notificación interna y alerta sonora. Se quitó la firma criptográfica.
- #38: la impresión directa sin diálogo depende del hardware y de un agente local (ARQUITECTURA §11); mostrar como "requiere configuración".

## 8. Inventario, abastecimiento y finanzas

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 39 | `inventario_control_de_stock_restoos` | Inventario | Encargado de inventario, Administrador | Escritorio, tablet | ingredients, warehouses, stock_movements | P1 | Referencia con ajustes |
| 40 | `escandallo_de_recetas_costos_restoos` | Recetas y costos | Administrador, Encargado de inventario | Escritorio | recipes, ingredients, unit_conversions, products | P1 | Referencia con ajustes |
| 41 | `compras_proveedores_restoos` | Compras | Encargado de compras | Escritorio | suppliers, purchase_orders | P1 | Referencia con ajustes |
| 42 | `recepci_n_de_mercader_a_orden_de_compra_restoos` | Compras / recepción | Encargado de inventario | Escritorio, tablet | purchase_receipts, stock_movements | P1 | Referencia con ajustes |
| 43 | `gastos_operativos_facturas_restoos` | Gastos | Administrador, Contador | Escritorio | expenses, expense_categories, attachments | P1 | Referencia con ajustes |
| 44 | `reportes_financieros_estado_de_resultados_p_l_restoos` | Reportes financieros | Propietario, Contador | Escritorio | orders, payments, expenses, recipes | P1 | Referencia con ajustes |

**Ajustes pendientes**

- #39–42: "Sugerencia IA" y "Órdenes sugeridas (IA)" **no están en el alcance**; tratarlas como sugerencias calculadas por reglas (stock mínimo) o retirarlas. Los datos del proveedor (NIT, SENASAG) son campos libres del proveedor, no integración.
- #43: la digitalización por OCR es una funcionalidad **no aprobada**; dejar solo la carga de adjuntos. "Factura" aquí es el documento del proveedor, no una factura emitida por el restaurante.
- #44: el P&L es estimación operativa y no sustituye la contabilidad. Las líneas "IVA ventas/compras" son estimadas y requieren validación con un contador antes de implementarse.

## 9. Clientes y canales adicionales (fase 6, no se desarrollan ahora)

| # | Carpeta | Módulo | Rol | Dispositivo | Dependencias | Prio. | Estado |
|---|---|---|---|---|---|---|---|
| 45 | `reservas_lista_de_espera_restoos` | Reservas y espera | Recepcionista, Gerente | Escritorio, tablet | reservations, tables, customers | P2 | Referencia con ajustes |
| 46 | `clientes_crm_fidelizaci_n_restoos` | Clientes y fidelización | Gerente, Propietario | Escritorio | customers, loyalty_accounts | P2 | Referencia con ajustes |
| 47 | `delivery_para_llevar_restoos` | Delivery y para llevar | Encargado de delivery, Cajero | Escritorio, tablet | delivery_orders, zones, couriers, orders | P2 | Referencia con ajustes |
| 48 | `men_digital_qr_carta_y_pedido_en_mesa` | Menú QR / carta | Cliente (público) | Móvil | products, availability, table_sessions | P2 | Referencia |
| 49 | `men_digital_qr_carrito_y_comanda_en_mesa` | Menú QR / carrito | Cliente (público) | Móvil | orders, idempotency | P2 | Referencia |
| 50 | `men_digital_qr_personalizaci_n_de_platillo` | Menú QR / personalización | Cliente (público) | Móvil | modifiers | P2 | Referencia |

**Necesidades para fases posteriores**

- #45: confirmaciones por WhatsApp y "Bot Concierge" son futuro; el MVP de reservas solo notifica internamente. Regla de no solapamiento (REGLAS_NEGOCIO RN-RES).
- #46: los montos del CRM se pasaron a `Bs`. Puntos y niveles son configurables por tenant; no hay campañas por WhatsApp/SMS hasta decidir el proveedor.
- #47: los canales externos (PedidosYa, Uber Eats, Rappi) se marcan como "futuro". Hoy solo existen pedidos propios (web/teléfono/mostrador). Rider y zonas son propios.
- #48–50: el QR público debe operar sin sesión; la identidad es la mesa + token de sesión de mesa con expiración, nunca un identificador manipulable.

## 10. Pantallas aún no diseñadas (documentadas para fases posteriores)

| Necesidad | Fase | Justificación | Dependencias |
|---|---|---|---|
| Superadmin: licencias y add-ons | 1–2 | Activar y desactivar módulos por tenant ya se hace en #3/#4; falta la vista de gestión continua | modules, plan_modules |
| Superadmin: logs y auditoría global | 2 | Separar auditoría de plataforma de la del tenant | platform_audit_log |
| Superadmin: métricas MRR/ARR | 7 | Requiere pagos registrados reales | subscription_payments |
| Superadmin: soporte y tickets | 8 | Solicitado en el documento maestro §3.1 | support_tickets |
| Mesero: lista de comandas activas y pase de cocina | 3 | Enlaces ya presentes en la barra inferior móvil | orders, kitchen_tickets |
| Selector de sucursal tras el login | 1 | Un usuario puede tener varias sucursales | membership_branch_roles |
| Exportación de datos del tenant (flujo completo) | 1 | Obligatoria en estado restringido | export jobs |
| Transferencia de stock entre almacenes o sucursales | 5 | Documento maestro §12.2 | stock_transfers |
| Devoluciones y reembolsos (formulario propio) | 4 | Hoy solo se aprueban en #33 | refunds |
| Turnos del personal (gestión) | 3 | Complementa #24 | shifts |
| Reserva pública web | 6 | Documento maestro §14 | reservations |
| Perfil de usuario en escritorio (idioma, 2FA) | 2 | Requisito de idiomas y seguridad | users |

## 11. Resumen

| Prioridad | Pantallas |
|---|---|
| P0 (MVP, fases 1–4) | 27 |
| P1 (fases 5 y 7 y mejoras operativas) | 17 |
| P2 (fase 6; no se desarrollan ahora) | 6 (más las 12 necesidades de §10) |

| Estado de aprobación | Pantallas |
|---|---|
| Referencia | 11 |
| Referencia con ajustes | 26 |
| Nueva (pendiente de revisión de negocio) | 13 |

Pantallas listas como referencia sin cambios pendientes: #18–#23, #25, #26 y #48–#50. Las pantallas que dependen de decisiones abiertas (DECISIONES_TECNICAS §3): #2 (O-11), #4 (O-06), #34 (O-12), #38 (O-09) y #28–#30 (O-10).
