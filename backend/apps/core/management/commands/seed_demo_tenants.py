"""Crea dos restaurantes FICTICIOS para demostrar el aislamiento (fase 0).

No es el flujo de aprovisionamiento real (F1, fase 1): aquí el tenant se crea con el alias
``platform`` y sus datos con el alias ``default`` en transacciones separadas, algo que el
aprovisionamiento definitivo evita con ``provisioning.seed_tenant``.
Es idempotente: puede ejecutarse varias veces.
"""
from django.core.management.base import BaseCommand

from apps.core.catalog import ROLES, defaults_for
from apps.core.models import Branch, Membership, MembershipBranchRole, Role, RolePermission
from apps.tenancy.context import tenant_context
from apps.tenancy.services import get_or_create_demo_tenant

DEMO = [
    ("la-terraza-demo", "La Terraza (demo)", [("CAL", "Calacoto / Central"), ("SOP", "Sopocachi")]),
    ("el-buen-sabor-demo", "El Buen Sabor (demo)", [("CAL", "Calacoto / Central"), ("CEN", "Centro")]),
]


def _owner_role() -> Role:
    role, created = Role.objects.get_or_create(
        base_code="PRO", defaults={"name": ROLES["PRO"], "is_system": True, "is_locked": True}
    )
    if created:
        for code in sorted(defaults_for("PRO")):
            RolePermission.objects.create(role=role, permission_id=code)
    return role


class Command(BaseCommand):
    help = "Crea dos tenants ficticios con sucursales y una membresía propietaria cada uno."

    def handle(self, *args, **options):
        for slug, name, branches in DEMO:
            tenant_id, created = get_or_create_demo_tenant(slug, name)
            with tenant_context(tenant_id):
                membership, _ = Membership.objects.get_or_create(display_name=f"Administrador {name}", defaults={"status": "active"})
                role = _owner_role()
                for code, branch_name in branches:
                    branch, _ = Branch.objects.get_or_create(code=code, defaults={"name": branch_name})
                    MembershipBranchRole.objects.get_or_create(membership=membership, branch=branch, role=role)
            self.stdout.write(f"{'creado' if created else 'existente'}: {name} (tenant {tenant_id}, membresía {membership.id})")
