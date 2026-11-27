"""Permisos efectivos de una membresía y su comprobación en cada endpoint (SEGURIDAD §3, RB-1..RB-8).

Reglas:

* Los permisos nunca se combinan entre sucursales (RB-8): en una sucursal valen los roles asignados allí,
  más los roles de alcance «todo el restaurante» (propietario, administrador, contador, auditor).
* La sucursal activa llega en ``X-Branch-Id`` y se valida; el servidor no confía en ella (RB-3).
* Sin cabecera: quien tiene una única sucursal y ningún rol global actúa en ella; en otro caso solo cuentan
  los roles globales.
* Un permiso de un módulo no habilitado no existe.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.conf import settings
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from apps.billing.access import enabled_modules

from .catalog import TENANT_SCOPE, module_of
from .models import Device, MembershipBranchRole, RolePermission

BRANCH_HEADER = "X-Branch-Id"
# Un PIN de pocos dígitos no abre la administración: eso exige correo y contraseña.
PIN_ALLOWED_CORE = frozenset({"core.notification.view"})


def pin_restricted(permissions: frozenset[str]) -> frozenset[str]:
    return frozenset(p for p in permissions if not p.startswith("core.") or p in PIN_ALLOWED_CORE)


@dataclass(frozen=True)
class Access:
    permissions: frozenset[str]
    branch_id: uuid.UUID | None
    branch_ids: frozenset[uuid.UUID] | None  # None = todas las sucursales
    role_codes: frozenset[str]


def effective_access(membership_id: uuid.UUID, branch_id: uuid.UUID | None = None) -> Access:
    """Debe llamarse dentro del contexto del tenant."""
    assignments = list(
        MembershipBranchRole.objects.filter(membership_id=membership_id).values_list("branch_id", "role_id", "role__base_code")
    )
    global_roles = {role for _, role, code in assignments if code in TENANT_SCOPE}
    assigned = {branch for branch, _, _ in assignments}
    visible = None if global_roles else frozenset(assigned)
    if branch_id is not None:
        if visible is not None and branch_id not in visible:
            raise PermissionDenied("No tienes acceso a esa sucursal.")
    elif not global_roles and len(assigned) == 1:
        branch_id = next(iter(assigned))
    roles = set(global_roles) | {role for branch, role, _ in assignments if branch == branch_id}
    codes = frozenset(code for _, role, code in assignments if role in roles and code)
    granted = set(RolePermission.objects.filter(role_id__in=roles).values_list("permission_id", flat=True))
    modules = enabled_modules()
    return Access(frozenset(p for p in granted if module_of(p) in modules), branch_id, visible, codes)


def request_access(request) -> Access:
    """Permisos de la petición actual (se calculan una vez por petición)."""
    cached = getattr(request, "_access", None)
    if cached is None:
        raw = request.headers.get(BRANCH_HEADER)
        try:
            branch_id = uuid.UUID(raw) if raw else None
        except ValueError as exc:
            raise PermissionDenied("Sucursal no válida.") from exc
        device_id = request._request.session.get("device_id")
        if device_id:  # terminal: solo su sucursal
            terminal_branch = Device.objects.values_list("branch_id", flat=True).get(pk=device_id)
            if branch_id not in (None, terminal_branch):
                raise PermissionDenied("Esta terminal pertenece a otra sucursal.")
            full = effective_access(request.user.membership_id, terminal_branch)
            cached = Access(
                pin_restricted(full.permissions), terminal_branch, frozenset({terminal_branch}), full.role_codes
            )
        else:
            cached = effective_access(request.user.membership_id, branch_id)
        if mfa_enrollment_required(request, cached):
            cached = Access(frozenset(), cached.branch_id, cached.branch_ids, cached.role_codes)
        request._access = cached
    return cached


def mfa_enrollment_required(request, access: Access) -> bool:
    session = request._request.session
    if not settings.MFA_REQUIRED_FOR_ADMINS or session.get("device_id"):  # el PIN ya excluye la administración
        return False
    return bool(access.role_codes & {"PRO", "ADM"}) and not session.get("mfa")


class HasDeclaredPermission(BasePermission):
    """Cada vista de restaurante declara ``required_permissions = {"<acción o método>": "<permiso>"}``.

    ``""`` = cualquier miembro. Una acción sin declarar se deniega (falla cerrado).
    """

    message = "No tienes permiso para esta operación."

    def has_permission(self, request, view):
        if request.method == "OPTIONS":
            return True
        key = getattr(view, "action", None) or request.method.lower()
        required = getattr(view, "required_permissions", {}).get(key)
        if required is None:
            # Un método no soportado se responde 405 después; todo lo demás se deniega.
            return request.method.lower() not in view.http_method_names or not hasattr(view, request.method.lower())
        access = request_access(request)
        return required == "" or required in access.permissions
