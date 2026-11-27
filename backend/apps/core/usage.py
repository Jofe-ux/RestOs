"""Uso actual de los limites del plan que son responsabilidad de ``core`` (RN-SUB-13)."""
from __future__ import annotations

import uuid

from apps.billing import hooks
from apps.tenancy.context import tenant_context


def active_branches(tenant_id: uuid.UUID) -> int:
    from .models import Branch

    with tenant_context(tenant_id):
        return Branch.objects.filter(is_active=True).count()


hooks.register_usage("max_branches", active_branches)


def is_owner_or_admin(membership_id: uuid.UUID) -> bool:
    """Propietario o administrador en alguna sucursal (RN-SUB-11). Se llama dentro del contexto del tenant."""
    from .models import MembershipBranchRole

    return MembershipBranchRole.objects.filter(membership_id=membership_id, role__base_code__in=("PRO", "ADM")).exists()


hooks.register_privileged(is_owner_or_admin)
