"""Edición de roles y asignaciones (SoD-5, 6, 7, 13; AC-RBAC-06, 07, 14; AC-RBAC-04 en HTTP)."""
import threading
import uuid

import pytest
from django.db import connections

from apps.audit.models import AuditLog
from apps.core.catalog import ROLES, defaults_for
from apps.core.models import Membership, MembershipBranchRole, Role, RolePermission
from apps.identity import services as identity
from apps.tenancy.context import tenant_context

from .conftest import grant_role

API = "/api/v1/"


def _seed(tenant, *codes):
    """Crea los roles base pedidos y devuelve ``{código: id}``."""
    result = {}
    with tenant_context(tenant.id):
        for code in codes or ROLES:
            role, created = Role.objects.get_or_create(
                base_code=code, defaults={"name": ROLES[code], "is_system": True, "is_locked": code == "PRO"}
            )
            if created:
                for permission in sorted(defaults_for(code)):
                    RolePermission.objects.create(role=role, permission_id=permission)
            result[code] = role.pk
    return result


def _member(tenant, role, owner_conn=None, account=False):
    with tenant_context(tenant.id):
        member = Membership.objects.create(display_name=f"{role} {uuid.uuid4().hex[:4]}", status="active")
        grant_role(member, role, [tenant.branches[0]])
    if account:
        _link_account(owner_conn, tenant, member)
    return member


def _link_account(owner_conn, tenant, member):
    ident = identity.create_identity(f"{uuid.uuid4().hex[:8]}@ejemplo.test", "contrasena-larga-123")
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(tenant.id)])
        owner_conn.execute("update memberships set identity_id = %s where id = %s", [ident.id, member.id])


def _assign(client, member, *pairs):
    body = {"assignments": [{"branch_id": str(b), "role_id": str(r)} for b, r in pairs]}
    return client.put(f"{API}employees/{member.id}/roles/", body, format="json")


def test_listar_roles_y_catalogo(make_tenant, api_client_for):
    t = make_tenant()
    _seed(t)
    client = api_client_for(t)
    roles = client.get(API + "roles/").json()
    assert {r["base_code"] for r in roles} == set(ROLES)
    catalog = client.get(API + "permissions/").json()
    by_code = {p["code"]: p for p in catalog}
    assert len(catalog) == 117 and by_code["core.role.manage"]["grantable"]
    assert not by_code["pos.payment.create"]["grantable"]  # el propietario no cobra por defecto
    assert api_client_for(t, _member(t, "MES")).get(API + "roles/").status_code == 403


def test_crear_y_editar_un_rol_propio(make_tenant, api_client_for):
    t = make_tenant()
    client = api_client_for(t)
    created = client.post(API + "roles/", {"name": "Revisor", "permissions": ["core.user.view"]}, format="json")
    assert created.status_code == 201, created.content
    url = f"{API}roles/{created.json()['id']}/"
    updated = client.put(url, {"name": "Revisora", "permissions": ["core.audit.view"]}, format="json")
    assert updated.json()["permissions"] == ["core.audit.view"] and updated.json()["name"] == "Revisora"
    duplicated = client.post(API + "roles/", {"name": "revisora", "permissions": []}, format="json")
    assert duplicated.status_code == 400
    unknown = client.post(API + "roles/", {"name": "x", "permissions": ["platform.tenant.view"]}, format="json")
    assert unknown.status_code == 400  # SoD-10
    with tenant_context(t.id):
        assert AuditLog.objects.filter(action__in=["role.create", "role.update"]).count() == 2


def test_nadie_otorga_lo_que_no_tiene(make_tenant, api_client_for):  # AC-RBAC-06 y 14
    t = make_tenant()
    ids = _seed(t, "CAJ")
    client = api_client_for(t)
    forbidden = client.post(API + "roles/", {"name": "Cobrador", "permissions": ["pos.payment.create"]}, format="json")
    assert forbidden.status_code == 403
    url = f"{API}roles/{ids['CAJ']}/"
    current = sorted(defaults_for("CAJ"))
    added = client.put(url, {"name": "Cajero", "permissions": [*current, "core.role.manage", "pos.discount.authorize"]},
                       format="json")
    assert added.status_code == 403  # un permiso nuevo ajeno (sin módulo) basta para rechazar todo
    fewer = client.put(url, {"name": "Cajero", "permissions": current[:-1]}, format="json")
    assert fewer.status_code == 200  # quitar sí se permite
    assert len(fewer.json()["permissions"]) == len(current) - 1


def test_el_rol_propietario_esta_bloqueado(make_tenant, api_client_for):
    t = make_tenant()
    ids = _seed(t, "PRO")
    with tenant_context(t.id):
        Role.objects.filter(pk=ids["PRO"]).update(is_locked=True)
    r = api_client_for(t).put(f"{API}roles/{ids['PRO']}/", {"name": "x", "permissions": []}, format="json")
    assert r.status_code == 403


def test_no_puedes_quitarte_la_administracion_editando_tu_rol(make_tenant, api_client_for):  # SoD-5
    t = make_tenant(role="ADM")
    ids = _seed(t, "ADM")
    client = api_client_for(t)
    without = sorted(defaults_for("ADM") - {"core.role.manage"})
    r = client.put(f"{API}roles/{ids['ADM']}/", {"name": "Administrador", "permissions": without}, format="json")
    assert r.status_code == 403
    assert "core.role.manage" in client.get(API + "me/").json()["permissions"]  # se revirtió


def test_asignar_roles_cambia_los_permisos_al_instante(make_tenant, api_client_for):  # AC-RBAC-04 (HTTP)
    t = make_tenant()
    ids = _seed(t, "ENC", "MES")
    waiter = _member(t, "MES")
    session = api_client_for(t, waiter)
    assert session.get(API + "employees/").status_code == 403
    admin = api_client_for(t)
    assert _assign(admin, waiter, (t.branches[0].id, ids["ENC"]), (t.branches[1].id, ids["MES"])).status_code == 204
    assert session.get(API + "employees/", HTTP_X_BRANCH_ID=str(t.branches[0].id)).status_code == 200
    assert session.get(API + "employees/", HTTP_X_BRANCH_ID=str(t.branches[1].id)).status_code == 403
    assert len(admin.get(f"{API}employees/{waiter.id}/roles/").json()["assignments"]) == 2
    assert _assign(admin, waiter).status_code == 400  # sin roles no: se da de baja


def test_siempre_queda_un_propietario(make_tenant, api_client_for, owner_conn):  # AC-RBAC-07, SoD-6
    t = make_tenant()
    ids = _seed(t, "PRO", "ADM", "GER")
    second = _member(t, "PRO", owner_conn, account=True)
    owner = api_client_for(t)
    # con dos propietarios, uno puede dejar de serlo y ser dado de baja
    assert _assign(owner, second, (t.branches[0].id, ids["GER"])).status_code == 204
    status = owner.put(f"{API}employees/{t.membership.id}/status/", {"active": False}, format="json")
    assert status.status_code == 403  # nadie se da de baja
    admin = api_client_for(t, _member(t, "ADM", owner_conn, account=True))
    assert _assign(admin, t.membership, (t.branches[0].id, ids["ADM"])).status_code == 403  # solo un propietario
    r = admin.put(f"{API}employees/{t.membership.id}/status/", {"active": False}, format="json")
    assert r.status_code == 403
    _link_account(owner_conn, t, t.membership)
    mine = _assign(owner, t.membership, (t.branches[0].id, ids["ADM"]))
    assert mine.status_code == 400 and "last_owner" in str(mine.json())


def test_dos_propietarios_no_pueden_destituirse_a_la_vez(make_tenant, api_client_for, owner_conn):
    t = make_tenant()
    ids = _seed(t, "PRO", "GER")
    other = _member(t, "PRO", owner_conn, account=True)
    results = []

    def demote(actor, target):
        try:
            client = api_client_for(t, actor)
            results.append(_assign(client, target, (t.branches[0].id, ids["GER"])).status_code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=demote, args=pair) for pair in ((t.membership, other), (other, t.membership))]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    with tenant_context(t.id):
        owners = MembershipBranchRole.objects.filter(role__base_code="PRO", membership__status="active")
        assert owners.values("membership_id").distinct().count() == 1, results
    assert results.count(204) == 1, results


def test_roles_globales_exigen_cuenta(make_tenant, api_client_for):
    t = make_tenant()
    ids = _seed(t, "ADM", "MES")
    pin_only = _member(t, "MES")
    r = _assign(api_client_for(t), pin_only, (t.branches[0].id, ids["ADM"]))
    assert r.status_code == 400 and "cuenta" in str(r.json())


def test_un_administrador_no_asigna_propietario_ni_un_rol_con_mas_permisos(make_tenant, api_client_for, owner_conn):
    t = make_tenant(role="ADM")
    ids = _seed(t, "PRO", "MES")
    waiter = _member(t, "MES", owner_conn, account=True)
    admin = api_client_for(t)
    assert _assign(admin, waiter, (t.branches[0].id, ids["PRO"])).status_code == 403
    with tenant_context(t.id):
        strong = Role.objects.create(name="Con cobros")
        RolePermission.objects.create(role=strong, permission_id="pos.payment.create")
    assert _assign(admin, waiter, (t.branches[0].id, strong.pk)).status_code == 403


@pytest.mark.parametrize("role", ["GER", "ENC", "MES", "CON", "AUD"])
def test_solo_propietario_y_administrador_cambian_roles(role, make_tenant, api_client_for):
    t = make_tenant()
    ids = _seed(t, "MES")
    actor, target = _member(t, role), _member(t, "MES")
    assert _assign(api_client_for(t, actor), target, (t.branches[0].id, ids["MES"])).status_code == 403
