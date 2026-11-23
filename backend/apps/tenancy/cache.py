"""Caché con prefijo de tenant obligatorio (ISO-15). Sin contexto de tenant, falla."""
from __future__ import annotations

from django.core.cache import cache as _cache

from .context import TenantContextMissing, get_current_tenant_id


def tenant_key(name: str) -> str:
    tenant_id = get_current_tenant_id()
    if tenant_id is None:
        raise TenantContextMissing("No se puede usar la caché de negocio sin contexto de tenant.")
    return f"t:{tenant_id}:{name}"


def get(name: str, default=None):
    return _cache.get(tenant_key(name), default)


def set(name: str, value, timeout: int | None = 300) -> None:  # noqa: A001
    _cache.set(tenant_key(name), value, timeout)


def delete(name: str) -> None:
    _cache.delete(tenant_key(name))
