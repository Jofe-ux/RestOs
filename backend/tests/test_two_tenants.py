"""Prueba fundamental de la fase 0 con dos restaurantes ficticios (criterio de salida)."""
from django.core.management import call_command

from apps.core.models import Branch, Membership
from apps.tenancy.context import tenant_context
from apps.tenancy.models import Tenant


def test_dos_restaurantes_ficticios_tienen_datos_independientes(api_client_for):
    call_command("seed_demo_tenants")
    call_command("seed_demo_tenants")  # idempotente
    a = Tenant.objects.get(slug="la-terraza-demo")
    b = Tenant.objects.get(slug="el-buen-sabor-demo")
    assert a.id != b.id
    with tenant_context(a.id):
        a_branches = {x.name for x in Branch.objects.all()}
        a_membership = Membership.objects.get()
    with tenant_context(b.id):
        b_branches = {x.name for x in Branch.objects.all()}
        b_membership = Membership.objects.get()
    # cada uno tiene sus propios datos; el código CAL existe en ambos sin conflicto
    assert a_branches == {"Calacoto / Central", "Sopocachi"}
    assert b_branches == {"Calacoto / Central", "Centro"}

    class T:  # adaptador mínimo para api_client_for
        pass

    ta, tb = T(), T()
    ta.id, ta.membership = a.id, a_membership
    tb.id, tb.membership = b.id, b_membership
    seen_a = {i["name"] for i in api_client_for(ta).get("/api/v1/branches/").json()}
    seen_b = {i["name"] for i in api_client_for(tb).get("/api/v1/branches/").json()}
    assert seen_a == a_branches
    assert seen_b == b_branches
    # una petición autenticada de A pide una sucursal de B por id: 404
    with tenant_context(b.id):
        b_branch_id = Branch.objects.get(code="CEN").id
    assert api_client_for(ta).get(f"/api/v1/branches/{b_branch_id}/").status_code == 404
