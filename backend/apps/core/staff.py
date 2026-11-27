"""Alta y baja de personal sin correo (ingresa con PIN). MATRIZ §3.1 notas ¹ y ²; SoD-7.

Los roles de alcance global (propietario, administrador, contador, auditor) exigen identidad con correo y se
asignan por invitación, no aquí.
"""
from __future__ import annotations

from django.db import connection
from rest_framework.exceptions import PermissionDenied

from apps.audit.services import record, register_auditable
from apps.tenancy.base import new_uuid

from .access import Access
from .catalog import ROLES, TENANT_SCOPE, defaults_for
from .models import Branch, EmployeeProfile, Membership, MembershipBranchRole, Role, RolePermission
from .roles import ensure_another_owner

STAFF_ROLES = tuple(code for code in ROLES if code not in TENANT_SCOPE)
BRANCH_MANAGER_ROLES = ("MES", "COC", "CAJ")  # lo que un encargado puede crear y gestionar

register_auditable("Employee", {"full_name", "role", "branch", "status"})


def assignable_roles(actor: Access) -> tuple[str, ...]:
    if actor.role_codes & {"PRO", "ADM"}:
        return STAFF_ROLES
    return BRANCH_MANAGER_ROLES if "ENC" in actor.role_codes else ()


def ensure_can_manage(actor: Access, membership: Membership) -> None:
    """El objetivo solo puede tener roles que el actor puede asignar, en sucursales del actor."""
    assignments = list(
        MembershipBranchRole.objects.filter(membership=membership).values_list("role__base_code", "branch_id")
    )
    # un encargado gestiona personal operativo; propietario y administrador, según a quién pueden invitar
    allowed = set(invitable_roles(actor))
    if actor.role_codes & {"PRO", "ADM"}:
        allowed.add("")  # roles propios del restaurante
    in_reach = all(actor.branch_ids is None or branch in actor.branch_ids for _, branch in assignments)
    if not assignments or not in_reach or any(code not in allowed for code, _ in assignments):
        raise PermissionDenied("No puedes gestionar a esta persona.")


def create_employee(actor: Access, *, full_name: str, role_code: str, branch: Branch) -> Membership:
    if role_code not in assignable_roles(actor):
        raise PermissionDenied("No puedes asignar ese rol.")
    if actor.branch_ids is not None and branch.pk not in actor.branch_ids:
        raise PermissionDenied("No tienes acceso a esa sucursal.")
    role = Role.objects.filter(base_code=role_code).first()
    if role is None:
        raise PermissionDenied("El rol no existe en este restaurante.")
    # SoD-7: el rol no puede dar permisos fuera de lo que el catálogo base permite repartir.
    extra = set(RolePermission.objects.filter(role=role).values_list("permission_id", flat=True)) - defaults_for(role_code)
    if extra and not actor.role_codes & {"PRO", "ADM"}:
        raise PermissionDenied("El rol tiene permisos que no puedes otorgar.")
    membership = Membership.objects.create(display_name=full_name, status="active")
    EmployeeProfile.objects.create(membership=membership, full_name=full_name)
    MembershipBranchRole.objects.create(membership=membership, branch=branch, role=role)
    record(
        "employee.create", "Employee", membership.pk, branch_id=branch.pk,
        after={"full_name": full_name, "role": role_code, "branch": str(branch.pk), "status": "active"},
    )
    return membership


def set_active(actor: Access, membership: Membership, active: bool) -> None:
    ensure_can_manage(actor, membership)
    if str(membership.pk) == str(getattr(actor, "membership_id", "")):
        raise PermissionDenied("No puedes darte de baja.")
    if membership.status not in ("active", "suspended"):
        raise PermissionDenied("Esta persona todavía no activó su acceso.")
    if not active and MembershipBranchRole.objects.filter(membership=membership, role__base_code="PRO").exists():
        ensure_another_owner(excluding=membership.pk)  # SoD-6
    before = membership.status
    membership.status = "active" if active else "suspended"
    membership.save()
    record("employee.status", "Employee", membership.pk, before={"status": before}, after={"status": membership.status})


def invitable_roles(actor: Access) -> tuple[str, ...]:
    """Con correo: el propietario invita cualquier rol; el administrador, todos menos propietario (nota ¹)."""
    if "PRO" in actor.role_codes:
        return tuple(ROLES)
    if "ADM" in actor.role_codes:
        return tuple(code for code in ROLES if code != "PRO")
    return BRANCH_MANAGER_ROLES if "ENC" in actor.role_codes else ()


def invite_member(actor: Access, *, full_name: str, email: str, role_code: str, branch: Branch) -> Membership:
    """Crea la membresía ``invited``. El correo y la identidad se completan al canjear la invitación."""
    if role_code not in invitable_roles(actor):
        raise PermissionDenied("No puedes asignar ese rol.")
    if actor.branch_ids is not None and branch.pk not in actor.branch_ids:
        raise PermissionDenied("No tienes acceso a esa sucursal.")
    role = Role.objects.filter(base_code=role_code).first()
    if role is None:
        raise PermissionDenied("El rol no existe en este restaurante.")
    email = email.strip().lower()
    with connection.cursor() as cursor:
        cursor.execute(
            "select 1 from memberships where lower(invited_email) = %s and status in ('invited', 'active', 'suspended')",
            [email],
        )
        if cursor.fetchone():
            raise AlreadyMember()
    membership_id = new_uuid()
    with connection.cursor() as cursor:
        cursor.execute(
            "insert into memberships (id, created_at, updated_at, display_name, status, invited_email, invited_at) "
            "values (%s, now(), now(), %s, 'invited', %s, now())",
            [membership_id, full_name, email],
        )
    membership = Membership.objects.get(pk=membership_id)
    EmployeeProfile.objects.create(membership=membership, full_name=full_name)
    MembershipBranchRole.objects.create(membership=membership, branch=branch, role=role)
    record(
        "employee.invite", "Employee", membership.pk, branch_id=branch.pk,
        after={"full_name": full_name, "role": role_code, "branch": str(branch.pk), "status": "invited"},
    )
    return membership


def ensure_can_invite(actor: Access, membership: Membership) -> None:
    codes = set(MembershipBranchRole.objects.filter(membership=membership).values_list("role__base_code", flat=True))
    branches = set(MembershipBranchRole.objects.filter(membership=membership).values_list("branch_id", flat=True))
    if not codes or not codes <= set(invitable_roles(actor)) or (actor.branch_ids is not None and not branches <= actor.branch_ids):
        raise PermissionDenied("No puedes gestionar a esta persona.")


class AlreadyMember(Exception):
    pass
