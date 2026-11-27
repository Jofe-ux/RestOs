"""Exportación de los datos del restaurante (RN-SUB-6 y 17, AC-SUB-04, ISO-10).

Solo incluye filas del tenant del contexto (RLS y filtro del ORM). Los datos personales salen enmascarados
salvo que quien exporta tenga ``core.data.export_personal`` y dé un motivo. Nunca salen hashes, PIN ni tokens.
Hoy cubre lo que existe en la fase 1; cada módulo nuevo debe añadir aquí sus datos.
"""
from __future__ import annotations

from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.sanitize import mask
from apps.billing.api import subscription_snapshot

from .models import (
    Branch,
    BranchSetting,
    Device,
    EmployeeProfile,
    Membership,
    MembershipBranchRole,
    Notification,
    PaymentMethod,
    Role,
    RolePermission,
    TenantSetting,
)

FORMAT_VERSION = 1
PERSONAL = ("phone", "national_id", "email")


def _rows(queryset, *fields) -> list[dict]:
    return list(queryset.order_by("pk").values(*fields))


def _restaurant() -> dict:
    with connection.cursor() as cursor:
        cursor.execute("select id, slug, trade_name, currency, timezone, locale, status from tenant_self_view")
        return dict(zip([c[0] for c in cursor.description], cursor.fetchone(), strict=True))


def _emails() -> dict:
    with connection.cursor() as cursor:
        cursor.execute("select id, invited_email from memberships where invited_email is not null")
        return dict(cursor.fetchall())


def build(include_personal: bool) -> dict:
    emails = _emails()
    members = _rows(Membership.objects, "id", "display_name", "status", "created_at")
    for member in members:
        member["email"] = emails.get(member["id"])
    profiles = _rows(EmployeeProfile.objects, "id", "membership_id", "full_name", "phone", "national_id", "hire_date")
    if not include_personal:
        for row in members + profiles:
            for key in PERSONAL:
                if row.get(key):
                    row[key] = mask(row[key])
    audit = _rows(
        AuditLog.objects, "id", "created_at", "action", "entity_type", "entity_id", "actor_type", "actor_membership_id",
        "changes", "reason", "result", "branch_id",
    )
    return {
        "format_version": FORMAT_VERSION,
        "generated_at": timezone.now(),
        "personal_data_included": include_personal,
        "restaurant": _restaurant(),
        "subscription": subscription_snapshot(),
        "branches": _rows(Branch.objects, "id", "code", "name", "is_active", "created_at"),
        "branch_settings": _rows(BranchSetting.objects, "id", "branch_id", "key", "value"),
        "settings": _rows(TenantSetting.objects, "id", "key", "value"),
        "payment_methods": _rows(PaymentMethod.objects, "id", "code", "name", "is_active", "requires_reference"),
        "memberships": members,
        "employee_profiles": profiles,
        "roles": _rows(Role.objects, "id", "name", "base_code", "is_system"),
        "role_permissions": _rows(RolePermission.objects, "id", "role_id", "permission_id", "limit_value"),
        "assignments": _rows(MembershipBranchRole.objects, "id", "membership_id", "branch_id", "role_id"),
        "devices": _rows(Device.objects, "id", "branch_id", "name", "kind", "revoked_at"),
        "notifications": _rows(Notification.objects, "id", "created_at", "kind", "title", "body", "severity"),
        "audit_log": audit,
    }
