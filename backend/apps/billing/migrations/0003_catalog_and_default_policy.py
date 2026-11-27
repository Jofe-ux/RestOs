"""Datos de referencia: catálogo de módulos (MODELO_NEGOCIO §4) y política por defecto (gracia 7 días, A-08).

Los planes y sus precios NO se siembran: son decisión comercial pendiente (O-06).
"""
import uuid

from django.db import migrations

MODULES = [
    ("core", "Acceso, roles, sucursales, configuración y auditoría", [], True),
    ("floor", "Mesas y salón", ["core"], False),
    ("menu", "Menú y productos", ["core"], False),
    ("orders", "Pedidos y mesero", ["floor", "menu"], False),
    ("kds", "Cocina", ["orders"], False),
    ("pos", "Punto de venta y caja", ["orders"], False),
    ("inventory", "Inventario y recetas", ["menu"], False),
    ("purchasing", "Compras y proveedores", ["inventory"], False),
    ("expenses", "Gastos", ["core"], False),
    ("reservations", "Reservas y lista de espera", ["floor"], False),
    ("crm", "Clientes y fidelización", ["core"], False),
    ("qr_menu", "Menú QR con pedidos", ["orders", "floor"], False),
    ("delivery", "Delivery y para llevar", ["orders"], False),
    ("reports", "Reportes avanzados y financieros", ["pos", "expenses"], False),
]

DEFAULT_POLICY_ID = uuid.UUID("0190f000-0000-7000-8000-000000000001")


def seed(apps, schema_editor):
    alias = schema_editor.connection.alias
    module_model = apps.get_model("billing", "Module")
    for code, name, depends, core in MODULES:
        module_model.objects.using(alias).update_or_create(
            code=code, defaults={"name": name, "depends_on": depends, "is_core": core}
        )
    policy_model = apps.get_model("billing", "BillingPolicy")
    policy_model.objects.using(alias).update_or_create(
        id=DEFAULT_POLICY_ID,
        defaults={"name": "Política por defecto", "notice_days": [15, 7, 3, 1], "grace_days": 7, "is_default": True},
    )


class Migration(migrations.Migration):
    dependencies = [("billing", "0002_privileges_views")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
