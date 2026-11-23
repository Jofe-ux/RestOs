"""Interfaz pública de auditoría. ``record`` escribe en la MISMA transacción de la operación (RN-AUD-1):
si la auditoría falla, la operación se revierte."""
from __future__ import annotations

from apps.tenancy.context import TenantContextMissing, get_current_membership_id, get_current_tenant_id, request_meta

from .models import AuditLog
from .sanitize import register_auditable, sanitize_changes

__all__ = ["record", "register_auditable"]


def record(
    action: str,
    entity_type: str,
    entity_id="",
    *,
    before: dict | None = None,
    after: dict | None = None,
    reason: str = "",
    authorized_by=None,
    result: str = "ok",
    branch_id=None,
    actor_name: str = "",
    actor_type: str | None = None,
) -> AuditLog:
    if get_current_tenant_id() is None:
        raise TenantContextMissing("No se puede auditar sin contexto de tenant.")
    membership_id = get_current_membership_id()
    info = request_meta.get() or {}
    return AuditLog.objects.create(
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id or ""),
        changes=sanitize_changes(entity_type, before, after),
        reason=reason[:300],
        authorized_by_membership_id=authorized_by,
        result=result,
        branch_id=branch_id,
        actor_membership_id=membership_id,
        actor_type=actor_type or ("membership" if membership_id else "system"),
        actor_name_snapshot=actor_name[:160],
        ip=info.get("ip"),
        request_id=info.get("request_id", ""),
        terminal_id=info.get("terminal_id", ""),
    )
