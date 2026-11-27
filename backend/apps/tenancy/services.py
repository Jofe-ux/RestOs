"""Interfaz pública de tenancy hacia otros módulos (P-15): los módulos no importan sus modelos."""
from __future__ import annotations

import uuid


def get_or_create_demo_tenant(slug: str, trade_name: str) -> tuple[uuid.UUID, bool]:
    """Solo desarrollo y pruebas. El alta real de tenants es el aprovisionamiento de la fase 1 (FLUJOS F1)."""
    from .models import Tenant

    tenant, created = Tenant.objects.get_or_create(slug=slug, defaults={"trade_name": trade_name, "status": "active"})
    return tenant.id, created


def list_active_tenant_ids() -> list[uuid.UUID]:
    """Para tareas de plataforma: enumera tenants SIN leer datos de negocio (alias ``platform``)."""
    from .models import Tenant

    return list(Tenant.objects.filter(status="active").values_list("id", flat=True))


def get_tenant_timezone(tenant_id: uuid.UUID) -> str:
    """Zona horaria del restaurante (alias ``platform``)."""
    from .models import Tenant

    return Tenant.objects.values_list("timezone", flat=True).get(pk=tenant_id)


def create_tenant(*, slug: str, trade_name: str, legal_name: str, currency: str, timezone: str) -> uuid.UUID:
    """Restaurante nuevo en estado ``provisioning`` (alias ``platform``; lo activa el aprovisionamiento)."""
    from .models import Tenant

    tenant = Tenant.objects.create(
        slug=slug, trade_name=trade_name, legal_name=legal_name, currency=currency, timezone=timezone,
        status="provisioning",
    )
    return tenant.id


def activate_tenant(tenant_id: uuid.UUID) -> None:
    from .models import Tenant

    Tenant.objects.filter(pk=tenant_id, status="provisioning").update(status="active")


def platform_tenants():
    """Listado para la API de plataforma (alias ``platform``; sin datos de negocio)."""
    from .models import Tenant

    return Tenant.objects.order_by("-created_at", "id")
