"""Crea dos restaurantes FICTICIOS para demostrar el aislamiento (fase 0).

No es el flujo de aprovisionamiento real (F1, fase 1): aquí el tenant se crea con el alias
``platform`` y sus datos con el alias ``default`` en transacciones separadas, algo que el
aprovisionamiento definitivo evita con ``provisioning.seed_tenant``.
Es idempotente: puede ejecutarse varias veces.
"""
from django.core.management.base import BaseCommand

from apps.core.models import Branch, Membership
from apps.tenancy.context import tenant_context
from apps.tenancy.services import get_or_create_demo_tenant

DEMO = [
    ("la-terraza-demo", "La Terraza (demo)", [("CAL", "Calacoto / Central"), ("SOP", "Sopocachi")]),
    ("el-buen-sabor-demo", "El Buen Sabor (demo)", [("CAL", "Calacoto / Central"), ("CEN", "Centro")]),
]


class Command(BaseCommand):
    help = "Crea dos tenants ficticios con sucursales y una membresía cada uno."

    def handle(self, *args, **options):
        for slug, name, branches in DEMO:
            tenant_id, created = get_or_create_demo_tenant(slug, name)
            with tenant_context(tenant_id):
                membership, _ = Membership.objects.get_or_create(display_name=f"Administrador {name}", defaults={"status": "active"})
                for code, branch_name in branches:
                    Branch.objects.get_or_create(code=code, defaults={"name": branch_name})
            self.stdout.write(f"{'creado' if created else 'existente'}: {name} (tenant {tenant_id}, membresía {membership.id})")
