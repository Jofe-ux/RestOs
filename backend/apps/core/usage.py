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
