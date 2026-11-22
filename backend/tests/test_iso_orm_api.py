"""Aislamiento a nivel de ORM y de API: ISO-02/03 (ORM), ISO-06, ISO-07 (parcial), ISO-12 (HTTP), ISO-27 (parcial)."""
import pytest
from django.db import IntegrityError, connections

from apps.core.models import Branch, BranchSetting
from apps.tenancy.context import TenantContextMissing, tenant_context


def test_orm_sin_contexto_falla_de_forma_explicita(make_tenant):
    make_tenant("Tenant A")
    with pytest.raises(TenantContextMissing):
        list(Branch.objects.all())
    with pytest.raises(TenantContextMissing):
        Branch(name="x", code="x").save()


def test_orm_el_filtro_y_rls_son_barreras_independientes(make_tenant):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    assert Branch.unscoped.count() == 0  # sin contexto: RLS devuelve 0 aunque el ORM no filtre
    with tenant_context(a.id):
        assert Branch.objects.count() == 2
        # Aun saltándose el filtro del ORM, RLS impide ver B
        assert Branch.unscoped.count() == 2
        assert not Branch.unscoped.filter(id=b.branches[0].id).exists()


def test_orm_no_se_puede_guardar_un_objeto_de_otro_tenant(make_tenant):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    with tenant_context(a.id):
        with pytest.raises(PermissionError):
            Branch(name="x", code="Z", tenant_id=b.id).save()
    with tenant_context(a.id):  # y saltándose la protección del ORM, RLS lo impide en la base
        from django.db import ProgrammingError

        with pytest.raises((ProgrammingError, IntegrityError)):
            Branch.unscoped.bulk_create([Branch(name="x", code="Z", tenant_id=b.id)])


def test_orm_la_clave_compuesta_rechaza_hijos_de_otro_tenant(make_tenant):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    with tenant_context(a.id):
        with pytest.raises(IntegrityError):
            BranchSetting.objects.create(branch_id=b.branches[0].id, key="k", value={})
    with tenant_context(a.id):
        BranchSetting.objects.create(branch_id=a.branches[0].id, key="k", value={"ok": True})


def test_api_a_solo_ve_lo_de_a_y_el_id_de_b_responde_404(make_tenant, api_client_for):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    client = api_client_for(a)
    resp = client.get("/api/v1/branches/")
    assert resp.status_code == 200
    ids = {item["id"] for item in resp.json()}
    assert ids == {str(x.id) for x in a.branches}
    assert client.get(f"/api/v1/branches/{b.branches[0].id}/").status_code == 404
    assert client.get(f"/api/v1/branches/{a.branches[0].id}/").status_code == 200


def test_api_rls_sigue_protegiendo_si_el_codigo_olvida_filtrar(make_tenant, api_client_for, monkeypatch):
    """Defensa en profundidad: aunque la vista use el manager SIN filtro, B sigue invisible."""
    from apps.core.api.views import BranchViewSet

    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    monkeypatch.setattr(BranchViewSet, "get_queryset", lambda self: Branch.unscoped.all())
    client = api_client_for(a)
    assert {i["id"] for i in client.get("/api/v1/branches/").json()} == {str(x.id) for x in a.branches}
    assert client.get(f"/api/v1/branches/{b.branches[0].id}/").status_code == 404


def test_api_el_tenant_no_se_puede_elegir_desde_el_cliente(make_tenant, api_client_for):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    client = api_client_for(a)
    resp = client.post("/api/v1/branches/", {"code": "NEW", "name": "Nueva", "tenant_id": str(b.id)}, format="json")
    assert resp.status_code == 201
    with tenant_context(a.id):
        assert Branch.objects.filter(code="NEW").exists()
    with tenant_context(b.id):
        assert not Branch.objects.filter(code="NEW").exists()
    # cabeceras que intentan fijar tenant/sucursal ajenos no tienen efecto
    resp = client.get("/api/v1/branches/", HTTP_X_TENANT_ID=str(b.id), HTTP_X_BRANCH_ID=str(b.branches[0].id))
    assert resp.status_code == 200
    assert {i["id"] for i in resp.json()} >= {str(x.id) for x in a.branches}
    assert str(b.branches[0].id) not in {i["id"] for i in resp.json()}


def test_api_sin_sesion_no_hay_datos_de_negocio(make_tenant):
    from rest_framework.test import APIClient

    make_tenant("Tenant A")
    client = APIClient()
    assert client.get("/api/v1/branches/").status_code == 401
    assert client.post("/api/v1/branches/", {"code": "X", "name": "x"}, format="json").status_code == 401


def test_api_la_membresia_de_otro_tenant_en_la_sesion_invalida_la_sesion(make_tenant, api_client_for):
    """El servidor revalida con RLS: una sesión con tenant A y membresía de B no pasa."""
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    client = api_client_for(a, membership=b.membership)
    resp = client.get("/api/v1/branches/")
    assert resp.status_code == 401
    assert resp.json()["code"] == "session_invalid"


def test_api_membresia_suspendida_o_tenant_suspendido_invalidan_la_sesion(make_tenant, api_client_for):
    a = make_tenant("Tenant A", membership_status="suspended")
    assert api_client_for(a).get("/api/v1/branches/").status_code == 401
    c = make_tenant("Tenant C", status="closed")
    assert api_client_for(c).get("/api/v1/branches/").status_code == 401


def test_http_la_conexion_reutilizada_no_conserva_el_contexto(make_tenant, api_client_for):
    """ISO-12 sobre HTTP: A, luego B, luego sin sesión, luego una petición que falla, siempre en la misma conexión."""
    from rest_framework.test import APIClient

    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    conn = connections["default"]
    with conn.cursor() as cur:
        cur.execute("select pg_backend_pid()")
        pid = cur.fetchone()[0]

    def current_setting():
        with conn.cursor() as cur:
            cur.execute("select nullif(current_setting('app.tenant_id', true), '')")
            return cur.fetchone()[0]

    for tenant in (a, b, a):
        client = api_client_for(tenant)
        assert {i["id"] for i in client.get("/api/v1/branches/").json()} == {str(x.id) for x in tenant.branches}
        assert current_setting() is None
        assert connections["default"].connection is not None
        with conn.cursor() as cur:
            cur.execute("select pg_backend_pid()")
            assert cur.fetchone()[0] == pid  # realmente es la misma conexión
    assert APIClient().get("/api/v1/branches/").status_code == 401
    assert current_setting() is None
    # petición que falla a mitad (código duplicado -> error): revierte y no deja contexto
    client = api_client_for(a)
    client.raise_request_exception = False
    resp = client.post("/api/v1/branches/", {"code": "S1", "name": "dup"}, format="json")
    assert resp.status_code >= 400
    assert current_setting() is None
    with tenant_context(b.id):
        assert Branch.objects.count() == 2


def test_tenant_self_view_via_orm_solo_la_fila_propia(make_tenant):
    a, _ = make_tenant("Tenant A"), make_tenant("Tenant B")
    with tenant_context(a.id), connections["default"].cursor() as cur:
        cur.execute("select id from tenant_self_view")
        assert cur.fetchall() == [(a.id,)]
