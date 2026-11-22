"""Interfaz pública de tenancy hacia otros módulos (P-15): los módulos no importan sus modelos."""
from __future__ import annotations

import uuid


def get_or_create_demo_tenant(slug: str, trade_name: str) -> tuple[uuid.UUID, bool]:
    """Solo desarrollo y pruebas. El alta real de tenants es el aprovisionamiento de la fase 1 (FLUJOS F1)."""
    from .models import Tenant

    tenant, created = Tenant.objects.get_or_create(slug=slug, defaults={"trade_name": trade_name, "status": "active"})
    return tenant.id, created
