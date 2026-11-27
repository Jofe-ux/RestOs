"""Edición de roles y asignaciones (MATRIZ §6: SoD-5, 6, 7 y 13; AC-RBAC-06, 07 y 14).

Reglas:

* Nadie AGREGA a un rol un permiso que no posee (quitar sí se permite). El rol Propietario no se edita.
* Nadie se quita a sí mismo la capacidad de administrar roles.
* Siempre queda al menos un propietario activo; solo un propietario toca a otro propietario.
* Los roles de todo el restaurante exigen una cuenta con correo (o una invitación pendiente).
"""
from __future__ import annotations

from django.db import connection
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import record, register_auditable

from .access import Access, effective_access
from .catalog import PERMISSIONS, TENANT_SCOPE
from .models import Branch, Membership, MembershipBranchRole, Role, RolePermission

register_auditable("Role", {"name", "permissions"})
register_auditable("Assignments", {"assignments"})

ADMIN_CAPABILITIES = frozenset({"core.role.manage", "core.user.manage_roles"})


class LastOwner(ValidationError):
    def __init__(self):
        super().__init__({"message": "El restaurante debe conservar al menos un propietario activo.", "code": "last_owner"})


def permissions_of(role: Role) -> set[str]:
    return set(RolePermission.objects.filter(role=role).values_list("permission_id", flat=True))


def _check_grantable(actor: Access, added: set[str]) -> None:
    unknown = added - set(PERMISSIONS)
    if unknown:
        raise ValidationError({"permissions": [f"Permisos desconocidos: {', '.join(sorted(unknown))}"]})
    foreign = added - actor.permissions
    if foreign:
        raise PermissionDenied(f"No puedes otorgar permisos que no tienes: {', '.join(sorted(foreign))}")


def _check_name(name: str, exclude=None) -> str:
    name = name.strip()
    if not name:
        raise ValidationError({"name": ["El nombre es obligatorio."]})
    if Role.objects.filter(name__iexact=name).exclude(pk=exclude).exists():
        raise ValidationError({"name": ["Ya existe un rol con ese nombre."]})
    return name


def create_role(actor: Access, *, name: str, permissions: set[str]) -> Role:
    _check_grantable(actor, permissions)
    role = Role.objects.create(name=_check_name(name))
    for code in sorted(permissions):
        RolePermission.objects.create(role=role, permission_id=code)
    record("role.create", "Role", role.pk, after={"name": role.name, "permissions": sorted(permissions)})
    return role


def update_role(actor: Access, actor_membership_id, role: Role, *, name: str, permissions: set[str]) -> Role:
    role = Role.objects.select_for_update().get(pk=role.pk)
    if role.is_locked:
        raise PermissionDenied("Este rol está bloqueado y no se puede editar.")
    current = permissions_of(role)
    # Los permisos de módulos hoy desactivados no son visibles para nadie: se conservan tal cual.
    _check_grantable(actor, permissions - current)
    before_name = role.name
    name = _check_name(name, exclude=role.pk) if not role.is_system else role.name
    RolePermission.objects.filter(role=role, permission_id__in=current - permissions).delete()
    for code in sorted(permissions - current):
        RolePermission.objects.create(role=role, permission_id=code)
    if name != role.name:
        role.name = name
        role.save()
    lost = ADMIN_CAPABILITIES & actor.permissions - effective_access(actor_membership_id, actor.branch_id).permissions
    if lost:  # la transacción completa se revierte
        raise PermissionDenied("No puedes quitarte a ti mismo la administración de roles.")
    record(
        "role.update", "Role", role.pk,
        before={"name": before_name, "permissions": sorted(current)},
        after={"name": role.name, "permissions": sorted(permissions)},
    )
    return role


def ensure_another_owner(excluding) -> None:
    """SoD-6. Un bloqueo por restaurante serializa las bajas de propietarios; se cuenta DESPUÉS de tomarlo."""
    with connection.cursor() as cursor:
        cursor.execute("select pg_advisory_xact_lock(hashtextextended('owners:' || current_tenant_id()::text, 0))")
    owners = (
        MembershipBranchRole.objects.filter(role__base_code="PRO", membership__status="active")
        .exclude(membership_id=excluding)
    )
    if not owners.exists():
        raise LastOwner()


def _has_account(membership: Membership) -> bool:
    if membership.status == "invited":
        return True
    with connection.cursor() as cursor:
        cursor.execute("select identity_id is not null from memberships where id = %s", [membership.pk])
        row = cursor.fetchone()
    return bool(row and row[0])


def set_assignments(actor: Access, actor_membership_id, target: Membership, assignments: list[tuple]) -> None:
    """Reemplaza las asignaciones ``(sucursal, rol)`` de una persona."""
    from .staff import invitable_roles

    pairs = {(branch, role) for branch, role in assignments}
    if not pairs:
        raise ValidationError({"assignments": ["Asigna al menos un rol; para retirar el acceso da de baja a la persona."]})
    branches = {b.pk: b for b in Branch.objects.filter(pk__in=[b for b, _ in pairs])}
    roles = {r.pk: r for r in Role.objects.filter(pk__in=[r for _, r in pairs])}
    if any(b not in branches or r not in roles for b, r in pairs):
        raise ValidationError({"assignments": ["Sucursal o rol desconocido."]})
    current = set(MembershipBranchRole.objects.filter(membership=target).values_list("branch_id", "role_id"))
    before_codes = set(
        MembershipBranchRole.objects.filter(membership=target).values_list("role__base_code", flat=True)
    )
    after_codes = {roles[r].base_code for _, r in pairs}
    if "PRO" in before_codes | after_codes and "PRO" not in actor.role_codes:
        raise PermissionDenied("Solo un propietario puede cambiar a un propietario.")
    allowed = set(invitable_roles(actor))
    for _branch, role_id in pairs - current:
        role = roles[role_id]
        if role.base_code:
            if role.base_code not in allowed:
                raise PermissionDenied("No puedes asignar ese rol.")
        else:
            _check_grantable(actor, permissions_of(role))
    if after_codes & TENANT_SCOPE and not _has_account(target):
        raise ValidationError(
            {"assignments": ["Los roles de todo el restaurante exigen una cuenta con correo: invita a esa persona."]}
        )
    if "PRO" in before_codes and "PRO" not in after_codes:
        ensure_another_owner(excluding=target.pk)
    for branch_id, role_id in current - pairs:
        MembershipBranchRole.objects.filter(membership=target, branch_id=branch_id, role_id=role_id).delete()
    for branch_id, role_id in pairs - current:
        MembershipBranchRole.objects.create(membership=target, branch_id=branch_id, role_id=role_id)
    if target.pk == actor_membership_id:
        lost = ADMIN_CAPABILITIES & actor.permissions - effective_access(actor_membership_id).permissions
        if lost:
            raise PermissionDenied("No puedes quitarte a ti mismo la administración.")
    describe = lambda items: sorted(f"{b}:{r}" for b, r in items)  # noqa: E731
    record("employee.roles", "Assignments", target.pk, before={"assignments": describe(current)},
           after={"assignments": describe(pairs)})
