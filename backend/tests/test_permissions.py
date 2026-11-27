"""Matriz de roles y permisos (MATRIZ_ROLES_PERMISOS; RB-1..RB-8; SoD-4, 8, 9, 10; P-30)."""
import re
import uuid
from pathlib import Path

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from psycopg import errors

from apps.billing.models import PlanModule, TenantModule
from apps.billing.services import sync_plan_modules
from apps.core.access import effective_access
from apps.core.catalog import PERMISSIONS, ROLES, TENANT_SCOPE, defaults_for, module_of
from apps.core.models import Membership, Permission, RolePermission
from apps.tenancy.context import tenant_context

from .conftest import grant_role, sql_session

NAV = Path(__file__).resolve().parents[2] / "frontend" / "src" / "shells" / "nav.ts"
ALL_MODULES = ["floor", "menu", "orders", "kds", "pos", "inventory", "purchasing", "expenses", "reservations", "crm",
               "qr_menu", "delivery", "reports"]


def _enable_all(tenant):
    plan = tenant.subscription.plan
    for code in ALL_MODULES:
        PlanModule.objects.get_or_create(plan=plan, module_id=code)
    sync_plan_modules(tenant.id, plan)


def _member(tenant, role, branches):
    with tenant_context(tenant.id):
        member = Membership.objects.create(display_name=f"Persona {role}", status="active")
        grant_role(member, role, branches)
    return member


# ------------------------------------------------------------------ reglas de la matriz
def test_roles_y_formato_del_catalogo():
    assert len(ROLES) == 13 and TENANT_SCOPE <= set(ROLES)
    for code, roles in PERMISSIONS.items():
        assert re.fullmatch(r"[a-z_]+(\.[a-z_]+){2}", code), code
        assert roles and roles <= set(ROLES), code
        assert not code.startswith("platform."), "SoD-10"


def test_el_propietario_hereda_al_administrador():
    assert defaults_for("ADM") <= defaults_for("PRO")


def test_cocina_no_cobra_ni_ve_costos_ni_ganancias():  # SoD-4
    for code in defaults_for("COC"):
        assert not code.startswith("pos.") and ".cost." not in code and ".profit." not in code, code


@pytest.mark.parametrize("role", ["MES", "COC", "CAJ"])
def test_nunca_autorizan(role):  # SoD-8
    assert not [c for c in defaults_for(role) if c.endswith(".authorize")]


def test_el_auditor_solo_lee_y_exporta_enmascarado():  # SoD-9, M-9
    codes = defaults_for("AUD")
    assert not [c for c in codes if not (c.rsplit(".", 1)[1].startswith("view") or c == "core.data.export")]
    assert "core.data.export_personal" not in codes


def test_dueno_y_administrador_no_cobran_ni_abren_caja():  # §3.4, mínimo privilegio
    for role in ("PRO", "ADM"):
        assert not {"pos.payment.create", "pos.session.open", "pos.session.close"} & defaults_for(role)


def test_ejemplos_de_la_matriz():
    assert PERMISSIONS["menu.price.modify"] == {"PRO", "ADM"}
    assert PERMISSIONS["core.branch.create"] == {"PRO", "ADM"}
    assert PERMISSIONS["pos.payment.create"] == {"GER", "ENC", "CAJ", "DEL"}
    assert PERMISSIONS["core.subscription.view"] == {"PRO", "ADM"}
    assert PERMISSIONS["orders.cancel.authorize"] == {"PRO", "ADM", "GER", "ENC"}


def test_la_base_de_datos_coincide_con_el_catalogo():
    stored = {p.code: set(p.default_roles) for p in Permission.objects.all()}
    assert stored == {code: set(roles) for code, roles in PERMISSIONS.items()}


def test_cada_permiso_del_menu_existe_en_el_catalogo():  # P-30
    source = NAV.read_text(encoding="utf-8") if NAV.exists() else ""
    if not source:
        pytest.skip("el frontend no está montado en este entorno")
    restaurant = source.split("export const superadminNav")[0]
    codes = [c for group in re.findall(r"permission: (\[[^\]]*\]|'[^']*')", restaurant) for c in re.findall(r"'([^']+)'", group)]
    assert codes
    unknown = [c for c in codes if c != "*.authorize" and c not in PERMISSIONS]
    assert not unknown, unknown
    for code in codes:
        if code != "*.authorize":
            assert module_of(code) in [*ALL_MODULES, "core"]


# ------------------------------------------------------------------ cálculo de permisos efectivos
def test_los_permisos_no_se_combinan_entre_sucursales(make_tenant):  # RB-8
    t = make_tenant(role=None)
    _enable_all(t)
    first, second = t.branches
    member = _member(t, "CAJ", [first])
    with tenant_context(t.id):
        grant_role(member, "COC", [second])
        in_first = effective_access(member.id, first.id)
        in_second = effective_access(member.id, second.id)
        nowhere = effective_access(member.id)
    assert "pos.payment.create" in in_first.permissions and "kds.item.update_state" not in in_first.permissions
    assert "kds.item.update_state" in in_second.permissions and "pos.payment.create" not in in_second.permissions
    assert nowhere.permissions == frozenset()  # dos sucursales y sin elegir: nada


def test_una_sola_sucursal_actua_en_ella_y_el_rol_global_vale_en_todas(make_tenant):
    t = make_tenant(role=None)
    _enable_all(t)
    first, second = t.branches
    waiter = _member(t, "MES", [first])
    admin = _member(t, "ADM", [first])
    with tenant_context(t.id):
        assert "orders.order.create" in effective_access(waiter.id).permissions
        assert effective_access(waiter.id).branch_ids == {first.id}
        everywhere = effective_access(admin.id, second.id)
    assert everywhere.branch_ids is None and "core.branch.create" in everywhere.permissions


def test_un_modulo_desactivado_retira_sus_permisos(make_tenant):
    t = make_tenant(role=None)
    cashier = _member(t, "CAJ", [t.branches[0]])
    with tenant_context(t.id):
        assert not [c for c in effective_access(cashier.id).permissions if c.startswith("pos.")]
    _enable_all(t)
    with tenant_context(t.id):
        assert "pos.payment.create" in effective_access(cashier.id).permissions
    TenantModule.objects.filter(tenant_id=t.id, module_id="pos").update(enabled=False)
    with tenant_context(t.id):
        assert "pos.payment.create" not in effective_access(cashier.id).permissions


# ------------------------------------------------------------------ cumplimiento en la API
@pytest.mark.parametrize("role", list(ROLES))
def test_rol_por_endpoint_de_sucursales(role, make_tenant, api_client_for):
    t = make_tenant(role=None)
    member = _member(t, role, [t.branches[0]])
    client = api_client_for(t, member)
    listed = client.get("/api/v1/branches/")
    assert listed.status_code == 200
    expected = 2 if role in TENANT_SCOPE else 1
    assert len(listed.json()) == expected, role
    other = client.get(f"/api/v1/branches/{t.branches[1].id}/")
    assert other.status_code == (200 if role in TENANT_SCOPE else 404)
    created = client.post("/api/v1/branches/", {"code": "N1", "name": "x"}, format="json")
    assert created.status_code == (201 if role in PERMISSIONS["core.branch.create"] else 403), role


def test_sin_rol_no_ve_sucursales_ni_crea(make_tenant, api_client_for):
    t = make_tenant(role=None)
    client = api_client_for(t)
    assert client.get("/api/v1/branches/").json() == []
    assert client.post("/api/v1/branches/", {"code": "N", "name": "x"}, format="json").status_code == 403


def test_la_cabecera_de_sucursal_se_valida(make_tenant, api_client_for):  # RB-3
    t, other = make_tenant(role=None), make_tenant()
    member = _member(t, "MES", [t.branches[0]])
    client = api_client_for(t, member)
    get = lambda value: client.get("/api/v1/me/", HTTP_X_BRANCH_ID=value).status_code  # noqa: E731
    assert get(str(t.branches[0].id)) == 200
    assert get(str(t.branches[1].id)) == 403
    assert get(str(other.branches[0].id)) == 403
    assert get(str(uuid.uuid4())) == 403
    assert get("no-es-un-uuid") == 403


def test_me_describe_a_la_membresia_activa(make_tenant, api_client_for):
    t = make_tenant()
    body = api_client_for(t).get("/api/v1/me/").json()
    assert body["roles"] == ["PRO"] and body["subscription_status"] == "active"
    assert "core.branch.create" in body["permissions"] and body["modules"] == ["core"]
    assert all(p.startswith("core.") for p in body["permissions"])  # solo módulos habilitados
    assert len(body["branches"]) == 2


def test_cada_vista_de_restaurante_declara_sus_permisos():
    def walk(patterns):
        for p in patterns:
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns)
            elif isinstance(p, URLPattern):
                yield p.callback

    from apps.core.access import HasDeclaredPermission

    missing, checked = [], 0
    for callback in walk(get_resolver().url_patterns):
        cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
        if cls is None or HasDeclaredPermission not in getattr(cls, "permission_classes", []):
            continue
        checked += 1
        actions = getattr(callback, "actions", None)
        names = list(actions.values()) if actions else [m for m in ("get", "post", "put", "patch", "delete") if hasattr(cls, m)]
        declared = getattr(cls, "required_permissions", {})
        missing += [f"{cls.__name__}.{n}" for n in names if declared.get(n) is None]
        missing += [f"{cls.__name__}: permiso desconocido {v}" for v in declared.values() if v and v not in PERMISSIONS]
    assert checked and not missing, missing


# ------------------------------------------------------------------ base de datos y siembra
def test_la_aplicacion_no_modifica_el_catalogo(make_tenant):
    t = make_tenant()
    for stmt in ("insert into permissions (code, default_roles) values ('x.y.z', '{}')",
                 "update permissions set default_roles = '{MES}'", "delete from permissions"):
        with sql_session("app", t.id) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(stmt)


def test_permisos_de_rol_aislados_por_restaurante(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    with sql_session("app", a.id) as cur:
        cur.execute("select distinct tenant_id from role_permissions")
        assert cur.fetchall() == [(a.id,)]
        cur.execute("select count(*) from role_permissions where tenant_id = %s", [b.id])
        assert cur.fetchone()[0] == 0


def test_el_alta_siembra_los_permisos_de_cada_rol():
    from apps.billing.models import Plan
    from apps.provisioning import services

    plan = Plan.objects.create(name=f"P {uuid.uuid4().hex[:8]}")
    slug = f"perm-{uuid.uuid4().hex[:8]}"
    job, _ = services.provision(
        services.Request(slug=slug, trade_name="Con permisos", plan_id=plan.pk, admin_name="Ana",
                         admin_email=f"{slug}@ejemplo.test"),
        idempotency_key=slug, actor="pruebas",
    )
    with tenant_context(job.tenant_id):
        seeded: dict[str, set] = {}
        for role_code, permission in RolePermission.objects.values_list("role__base_code", "permission_id"):
            seeded.setdefault(role_code, set()).add(permission)
    assert seeded == {role: set(defaults_for(role)) for role in ROLES}
