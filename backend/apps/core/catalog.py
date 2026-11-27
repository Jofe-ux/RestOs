"""Catálogo de permisos y roles base (docs/MATRIZ_ROLES_PERMISOS.md §3 y §4; P-30).

Es la ÚNICA fuente: de aquí salen la tabla global ``permissions``, la siembra de ``role_permissions``,
la comprobación del menú y las pruebas. Cambiarlo exige una migración que lo vuelva a volcar.

Reglas aplicadas: el Propietario hereda todo lo del Administrador (§2); los permisos ``*.authorize`` nunca van
a mesero, cocina ni cajero (SoD-8); cocina no tiene ``pos.*`` ni costos (SoD-4); el auditor solo lee y
exporta con datos enmascarados (SoD-9).
"""
from __future__ import annotations

ROLES: dict[str, str] = {
    "PRO": "Propietario",
    "ADM": "Administrador",
    "GER": "Gerente / Supervisor",
    "ENC": "Encargado de sucursal",
    "MES": "Mesero",
    "COC": "Cocina",
    "CAJ": "Cajero",
    "REC": "Recepcionista",
    "INV": "Encargado de inventario",
    "COM": "Encargado de compras",
    "DEL": "Encargado de delivery",
    "CON": "Contador",
    "AUD": "Auditor",
}
# Alcance «todo el restaurante»: sus permisos valen en todas las sucursales (§2, columna «Alcance habitual»).
TENANT_SCOPE = frozenset({"PRO", "ADM", "CON", "AUD"})
ALL = " ".join(ROLES)

# código -> roles que lo reciben por defecto (PRO se añade automáticamente a todo lo de ADM)
_GRANTS: dict[str, str] = {
    # núcleo
    "core.settings.view": "ADM GER ENC CON AUD",
    "core.settings.manage": "ADM",
    "core.branch.view": "ADM GER ENC CON AUD",
    "core.branch.create": "ADM",
    "core.branch.modify": "ADM",
    "core.branch.deactivate": "PRO",
    "core.user.view": "ADM GER ENC AUD",
    "core.user.create": "ADM ENC",
    "core.user.modify": "ADM",
    "core.user.deactivate": "ADM",
    "core.user.manage_roles": "ADM",
    "core.role.view": "ADM AUD",
    "core.role.manage": "ADM",
    "core.device.view": "ADM GER ENC AUD",
    "core.device.manage": "ADM",
    "core.audit.view": "ADM GER ENC AUD",
    "core.notification.view": ALL,
    "core.notification.manage": "ADM",
    "core.subscription.view": "ADM",
    "core.data.export": "ADM CON AUD",
    "core.data.export_personal": "ADM",
    "printing.printer.view": "ADM GER ENC CAJ AUD",
    "printing.printer.modify": "ADM ENC",
    "printing.printer.manage": "ADM",
    # salón
    "floor.table.view": "ADM GER ENC MES CAJ REC AUD",
    "floor.layout.manage": "ADM GER ENC",
    "floor.layout.create": "ADM",
    "floor.session.view": "ADM GER ENC MES CAJ REC AUD",
    "floor.session.open": "GER ENC MES REC",
    "floor.session.modify": "GER ENC MES",
    "floor.session.transfer": "GER ENC",
    # menú
    "menu.catalog.view": ALL,
    "menu.catalog.manage": "ADM",
    "menu.catalog.describe": "ADM GER ENC",
    "menu.availability.view": "ADM GER ENC MES COC CAJ INV AUD",
    "menu.availability.modify": "ADM GER ENC MES COC INV",
    "menu.price.view": "ADM GER ENC MES CAJ DEL CON AUD",
    "menu.price.modify": "ADM",
    "menu.cost.view": "ADM GER ENC INV COM CON AUD",
    # pedidos
    "orders.order.view": "ADM GER ENC MES CAJ DEL CON AUD",
    "orders.order.create": "GER ENC MES CAJ DEL",
    "orders.order.modify": "GER ENC MES CAJ DEL",
    "orders.round.send": "GER ENC MES CAJ DEL",
    "orders.item.remove_before_send": "GER ENC MES CAJ DEL",
    "orders.item.cancel_after_send": "MES CAJ DEL",
    "orders.cancel.authorize": "ADM GER ENC",
    "orders.bill_reopen.request": "CAJ",
    "orders.bill_reopen.authorize": "ADM GER ENC",
    # cocina
    "kds.ticket.view": "ADM GER ENC COC CON AUD",
    "kds.item.update_state": "GER ENC COC",
    "kds.priority.manage": "GER ENC COC",
    "kds.station.view": "ADM GER ENC COC AUD",
    "kds.station.manage": "ADM GER ENC",
    # punto de venta y caja
    "pos.account.view": "ADM GER ENC MES CAJ DEL CON AUD",
    "pos.payment.create": "GER ENC CAJ DEL",
    "pos.bill.split": "GER ENC CAJ",
    "pos.tip.create": "GER ENC CAJ",
    "pos.discount.apply": "GER ENC CAJ DEL",
    "pos.discount.authorize": "ADM GER ENC",
    "pos.refund.request": "CAJ",
    "pos.refund.authorize": "ADM GER ENC",
    "pos.payment_void.request": "CAJ",
    "pos.payment_void.authorize": "ADM GER ENC",
    "pos.receipt.issue": "GER ENC CAJ DEL",
    "pos.receipt.view": "ADM GER ENC CAJ DEL CON AUD",
    "pos.session.open": "GER ENC CAJ",
    "pos.session.movement": "GER ENC CAJ",
    "pos.session.close": "GER ENC CAJ",
    "pos.session.view": "ADM GER ENC CAJ CON AUD",
    "pos.cash_difference.authorize": "ADM GER ENC",
    # inventario y compras
    "inventory.warehouse.view": "ADM GER ENC INV COM CON AUD",
    "inventory.warehouse.manage": "ADM INV",
    "inventory.stock.view": "ADM GER ENC COC INV COM CON AUD",
    "inventory.stock.manage": "ADM INV",
    "inventory.recipe.view": "ADM GER ENC COC INV COM CON AUD",
    "inventory.recipe.manage": "ADM INV",
    "inventory.movement.view": "ADM GER ENC INV COM CON AUD",
    "inventory.stock.adjust": "ADM GER ENC INV",
    "inventory.stock_adjust.authorize": "ADM GER ENC",
    "inventory.transfer.create": "ADM INV",
    "inventory.transfer.authorize": "GER ENC",
    "purchasing.supplier.view": "ADM GER ENC INV COM CON AUD",
    "purchasing.supplier.manage": "ADM COM",
    "purchasing.po.view": "ADM GER ENC INV COM CON AUD",
    "purchasing.po.manage": "ADM COM",
    "purchasing.receipt.create": "ADM ENC INV",
    "purchasing.supplier_payment.propose": "ADM COM CON",
    "purchasing.supplier_payment.authorize": "ADM",
    "purchasing.supplier_payment.pay": "ADM CON",
    # gastos
    "expenses.expense.view": "ADM GER ENC CON AUD",
    "expenses.expense.create": "ADM GER ENC CON",
    "expenses.expense.authorize": "ADM GER ENC",
    "expenses.expense.pay": "ADM CON",
    "expenses.petty_cash.manage": "ADM GER ENC CAJ",
    # reservas, clientes, delivery, menú QR
    "reservations.reservation.view": "ADM GER ENC MES CAJ REC AUD",
    "reservations.reservation.manage": "ADM GER ENC REC",
    "crm.customer.view": "ADM GER ENC MES CAJ REC DEL CON AUD",
    "crm.customer.manage": "ADM GER ENC REC DEL",
    "crm.customer.view_personal": "ADM GER ENC REC DEL",
    "crm.loyalty.view": "ADM GER ENC MES CAJ REC CON AUD",
    "crm.loyalty.manage": "ADM GER ENC",
    "delivery.order.view": "ADM GER ENC COC CAJ DEL CON AUD",
    "delivery.order.create": "GER ENC CAJ DEL",
    "delivery.order.manage": "ADM GER ENC DEL",
    "delivery.zone.view": "ADM GER ENC DEL AUD",
    "delivery.zone.manage": "ADM GER ENC DEL",
    "delivery.courier.view": "ADM GER ENC DEL AUD",
    "delivery.courier.manage": "ADM GER ENC DEL",
    "qr_menu.config.view": "ADM GER ENC AUD",
    "qr_menu.config.manage": "ADM GER ENC",
    # reportes
    "reports.sales.view": "ADM GER ENC MES CAJ DEL CON AUD",
    "reports.sales.view_other_branches": "ADM CON AUD",
    "reports.consolidated.view": "ADM CON AUD",
    "reports.profit.view": "ADM GER ENC CON AUD",
    "reports.financial.view": "ADM CON AUD",
    "reports.inventory.view": "ADM GER ENC INV COM CON AUD",
    "reports.staff.view": "ADM GER ENC MES CAJ AUD",
}


def _expand(roles: str) -> frozenset[str]:
    codes = set(roles.split())
    if "ADM" in codes:
        codes.add("PRO")
    return frozenset(codes)


PERMISSIONS: dict[str, frozenset[str]] = {code: _expand(roles) for code, roles in _GRANTS.items()}

# prefijo del permiso -> módulo que debe estar habilitado
_MODULE_OF_PREFIX = {"printing": "pos"}


def module_of(code: str) -> str:
    prefix = code.split(".", 1)[0]
    return _MODULE_OF_PREFIX.get(prefix, prefix)


def defaults_for(role_code: str) -> frozenset[str]:
    return frozenset(code for code, roles in PERMISSIONS.items() if role_code in roles)
