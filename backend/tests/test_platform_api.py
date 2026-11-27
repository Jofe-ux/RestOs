"""API de plataforma: segundo factor, sesiones, permisos por rol y operaciones (RF-PLT-01..12, 19)."""
import datetime as dt
import re
import time
import uuid
from io import StringIO
from urllib.parse import parse_qs, urlparse

import pytest
from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import URLPattern
from django.utils import timezone
from psycopg import errors
from rest_framework.test import APIClient

from apps.billing.models import PlatformAuditLog, Subscription
from apps.identity import totp
from apps.platform_admin import services
from apps.platform_admin.api.base import PlatformView
from apps.platform_admin.models import PlatformUser
from apps.platform_admin.permissions import PERMISSIONS, ROLE_PERMISSIONS
from apps.platform_admin.urls import urlpatterns
from apps.tenancy.models import Tenant

from .conftest import sql_session

PASSWORD = "una-contrasena-de-plataforma-1"
BASE = "/api/v1/platform/"


def _ip():
    return f"10.7.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"


def _user(role="superadmin"):
    email = f"{role}-{uuid.uuid4().hex[:8]}@ejemplo.test"
    user, uri = services.create_user(email, PASSWORD, role, actor="pruebas")
    user.secret = parse_qs(urlparse(uri).query)["secret"][0]
    return user


def _code(user, offset=0):
    return totp.code_at(user.secret, int(time.time() // totp.PERIOD) + offset)


def _login(client, user, password=PASSWORD, code=None, csrf=None):
    extra = {"HTTP_X_CSRFTOKEN": csrf} if csrf else {}
    body = {"email": user.email, "password": password, "code": code or _code(user)}
    return client.post(BASE + "auth/login/", body, format="json", **extra)


@pytest.fixture
def platform_client():
    def factory(role="superadmin"):
        client = APIClient(REMOTE_ADDR=_ip())
        user = _user(role)
        assert _login(client, user).status_code == 200
        client.user = user
        return client

    return factory


# ------------------------------------------------------------------ segundo factor
@pytest.mark.parametrize(
    "timestamp, expected",
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037")],
)
def test_totp_cumple_los_vectores_del_rfc_6238(timestamp, expected):
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890"
    assert totp.code_at(secret, timestamp // totp.PERIOD) == expected


def test_totp_tolera_un_paso_y_rechaza_repeticion():
    secret, now = totp.new_secret(), 1_000_000.0
    step = int(now // totp.PERIOD)
    for offset in (-1, 0, 1):
        assert totp.matching_step(secret, totp.code_at(secret, step + offset), now, 0) == step + offset
    assert totp.matching_step(secret, totp.code_at(secret, step + 2), now, 0) is None
    assert totp.matching_step(secret, totp.code_at(secret, step), now, step) is None
    assert totp.matching_step(secret, "abcdef", now, 0) is None


def test_el_secreto_se_guarda_cifrado():
    user = _user()
    stored = PlatformUser.objects.get(pk=user.pk).totp_secret_enc
    assert user.secret not in stored and totp.decrypt(stored) == user.secret
    assert PlatformUser.objects.get(pk=user.pk).password_hash.startswith("argon2")


# ------------------------------------------------------------------ inicio de sesión y sesión
def test_login_correcto_y_yo():
    client, user = APIClient(REMOTE_ADDR=_ip()), _user("billing")
    r = _login(client, user)
    assert r.status_code == 200 and r.json()["role"] == "billing"
    assert client.get(BASE + "auth/me/").json()["permissions"] == sorted(ROLE_PERMISSIONS["billing"])
    assert client.post(BASE + "auth/logout/").status_code == 204
    assert client.get(BASE + "auth/me/").status_code in (401, 403)


def test_todos_los_fallos_de_login_responden_igual():
    user, inactive = _user(), _user()
    services.deactivate(inactive.pk, actor="pruebas")
    ghost = _user()
    ghost.email = "nadie@ejemplo.test"
    responses = [
        _login(APIClient(REMOTE_ADDR=_ip()), user, password="incorrecta-incorrecta"),
        _login(APIClient(REMOTE_ADDR=_ip()), user, code="000000" if _code(user) != "000000" else "111111"),
        _login(APIClient(REMOTE_ADDR=_ip()), inactive),
        _login(APIClient(REMOTE_ADDR=_ip()), ghost),
        APIClient(REMOTE_ADDR=_ip()).post(BASE + "auth/login/", {"email": user.email, "password": PASSWORD}, format="json"),
    ]
    assert {r.status_code for r in responses} == {401}
    assert len({str(r.json()) for r in responses}) == 1


def test_un_codigo_no_sirve_dos_veces():
    user = _user()
    code = _code(user)
    assert _login(APIClient(REMOTE_ADDR=_ip()), user, code=code).status_code == 200
    assert _login(APIClient(REMOTE_ADDR=_ip()), user, code=code).status_code == 401


def test_bloqueo_tras_cinco_fallos_y_auditoria():
    user = _user()
    for _ in range(5):
        _login(APIClient(REMOTE_ADDR=_ip()), user, password="incorrecta-incorrecta")
    assert _login(APIClient(REMOTE_ADDR=_ip()), user).status_code == 401
    assert PlatformUser.objects.get(pk=user.pk).locked_until > timezone.now()
    assert PlatformAuditLog.objects.filter(entity_id=str(user.pk), action="platform.login_failed").count() == 5


def test_limite_por_origen():
    user, ip = _user(), _ip()
    with override_settings(LOGIN_THROTTLE_RATE="2/min"):
        codes = [_login(APIClient(REMOTE_ADDR=ip), user, password="x" * 12).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


def test_desactivar_cierra_la_sesion_abierta(platform_client):
    client = platform_client()
    assert client.get(BASE + "tenants/").status_code == 200
    services.deactivate(client.user.pk, actor="pruebas")
    assert client.get(BASE + "tenants/").status_code in (401, 403)


def test_csrf_en_login_y_en_escrituras():
    client, user = APIClient(REMOTE_ADDR=_ip(), enforce_csrf_checks=True), _user()
    assert _login(client, user).status_code == 403  # sin token
    client.get("/api/v1/auth/csrf/")
    token = client.cookies["csrftoken"].value
    assert _login(client, user, csrf=token).status_code == 200
    token = client.cookies["csrftoken"].value
    assert client.post(BASE + "auth/logout/").status_code == 403
    assert client.post(BASE + "auth/logout/", HTTP_X_CSRFTOKEN=token).status_code == 204


def test_una_sesion_de_plataforma_no_entra_a_la_api_de_un_restaurante(platform_client):
    assert platform_client().get("/api/v1/branches/").status_code in (401, 403)


# ------------------------------------------------------------------ autorización
def _routes():
    for p in urlpatterns:
        assert isinstance(p, URLPattern)
        path = "/api/v1/" + re.sub(
            r"<(\w+):(\w+)>", lambda m: str(uuid.uuid4()) if m.group(1) == "uuid" else "menu", str(p.pattern)
        )
        yield p, path


def test_todas_las_vistas_declaran_un_permiso_conocido_por_metodo():
    for pattern, _ in _routes():
        cls = pattern.callback.view_class
        if cls.__name__ == "LoginView":
            continue
        assert issubclass(cls, PlatformView), cls
        methods = [m for m in ("get", "post", "put", "patch", "delete") if hasattr(cls, m)]
        for method in methods:
            required = cls.required_permissions.get(method)
            assert required == "" or required in PERMISSIONS, f"{cls.__name__}.{method}"
        assert required != "" or cls.__name__ in ("LogoutView", "MeView")


def test_ninguna_ruta_de_plataforma_admite_anonimos_ni_sesiones_de_restaurante(make_tenant, api_client_for):
    tenant_client, anonymous = api_client_for(make_tenant()), APIClient()
    checked = 0
    for pattern, path in _routes():
        cls = pattern.callback.view_class
        if cls.__name__ == "LoginView":
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            if hasattr(cls, method):
                for client in (tenant_client, anonymous):
                    assert getattr(client, method)(path).status_code in (401, 403), (method, path)
                    checked += 1
    assert checked > 50


@pytest.mark.parametrize("role", ["billing", "support", "auditor"])
def test_cada_rol_solo_hace_lo_que_tiene_permitido(role, platform_client):
    client = platform_client(role)
    for pattern, path in _routes():
        cls = pattern.callback.view_class
        if cls.__name__ in ("LoginView", "LogoutView", "MeView"):
            continue
        for method, required in cls.required_permissions.items():
            status = getattr(client, method)(path, format="json").status_code
            if required in ROLE_PERMISSIONS[role]:
                assert status != 403, (role, method, path)
            else:
                assert status == 403, (role, method, path, status)


def test_la_tabla_de_usuarios_es_solo_de_la_plataforma():
    for role in ("app",):
        with sql_session(role) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("select * from platform_users")
    with sql_session("platform") as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("delete from platform_users")


# ------------------------------------------------------------------ operaciones
def _plan_body(**kw):
    body = {
        "name": f"Plan {uuid.uuid4().hex[:8]}", "trial_days": 0,
        "modules": [{"module": "floor"}, {"module": "menu"}, {"module": "orders"},
                    {"module": "kds", "included": False, "addon_price": "25.00"}],
        "limits": {"max_branches": 3},
    }
    body.update(kw)
    return body


def test_planes_modulos_y_precios(platform_client):
    client = platform_client()
    assert len(client.get(BASE + "modules/").json()) == 14
    created = client.post(BASE + "plans/", _plan_body(), format="json")
    assert created.status_code == 201, created.json()
    plan = created.json()
    assert plan["limits"] == {"max_branches": 3} and len(plan["modules"]) == 4
    price = {"billing_cycle": "monthly", "currency": "BOB", "amount": "150.00", "valid_from": "2027-01-01"}
    assert client.post(f"{BASE}plans/{plan['id']}/prices/", price, format="json").status_code == 201
    assert client.post(f"{BASE}plans/{plan['id']}/prices/", price, format="json").status_code == 409
    updated = client.put(f"{BASE}plans/{plan['id']}/", _plan_body(name=plan["name"], limits={}), format="json")
    assert updated.status_code == 200 and updated.json()["limits"] == {}
    broken = client.post(BASE + "plans/", _plan_body(modules=[{"module": "kds"}]), format="json")
    assert broken.status_code == 409 and broken.json()["code"] == "module_error"
    assert client.post(BASE + "plans/", _plan_body(limits={"otro": 1}), format="json").status_code == 400


def test_alta_por_api_idempotente(platform_client):
    client = platform_client()
    plan = client.post(BASE + "plans/", _plan_body(), format="json").json()
    slug = f"api-{uuid.uuid4().hex[:8]}"
    body = {"slug": slug, "trade_name": "Por API", "plan_id": plan["id"], "admin_name": "Ana",
            "admin_email": f"{slug}@ejemplo.test"}
    assert client.post(BASE + "tenants/", body, format="json").json()["code"] == "idempotency_key_required"
    mail.outbox.clear()
    first = client.post(BASE + "tenants/", body, format="json", HTTP_IDEMPOTENCY_KEY=slug)
    assert first.status_code == 201 and first.json()["job_status"] == "completed", first.json()
    again = client.post(BASE + "tenants/", body, format="json", HTTP_IDEMPOTENCY_KEY=slug)
    assert again.status_code == 200 and again.json()["tenant_id"] == first.json()["tenant_id"]
    assert len(mail.outbox) == 1 and Tenant.objects.filter(slug=slug).count() == 1
    taken = client.post(BASE + "tenants/", body, format="json", HTTP_IDEMPOTENCY_KEY=slug + "-otra")
    assert taken.status_code == 409 and taken.json()["code"] == "slug_taken"
    bad_zone = {**body, "slug": slug + "z", "timezone": "Marte/Base"}
    assert client.post(BASE + "tenants/", bad_zone, format="json", HTTP_IDEMPOTENCY_KEY=slug + "z").status_code == 400
    entry = PlatformAuditLog.objects.get(tenant_id=first.json()["tenant_id"], action="tenant.provision")
    assert entry.actor == f"platform:{client.user.email}"

    tenant_id = first.json()["tenant_id"]
    detail = client.get(f"{BASE}tenants/{tenant_id}/").json()
    assert detail["modules"] == ["floor", "menu", "orders"] and detail["provisioning_status"] == "completed"
    assert detail["subscription"]["plan_name"] == plan["name"]
    assert any(t["id"] == tenant_id for t in client.get(BASE + "tenants/?q=Por API").json())
    resent = client.post(f"{BASE}tenants/{tenant_id}/invitation/")
    assert resent.status_code == 200 and len(mail.outbox) == 2

    module = f"{BASE}tenants/{tenant_id}/modules/"
    assert client.put(module + "kds/").status_code == 204
    assert client.delete(module + "orders/").json()["code"] == "module_error"  # kds depende de orders
    assert client.delete(module + "kds/").status_code == 204
    assert client.put(module + "inventory/").status_code == 409  # el plan no lo ofrece
    limits = f"{BASE}tenants/{tenant_id}/limits/"
    assert client.put(limits, {"limits": {"max_branches": 9}}, format="json").status_code == 204
    assert client.get(f"{BASE}tenants/{tenant_id}/").json()["limit_overrides"] == {"max_branches": 9}


def test_ciclo_de_cobranza_por_api(make_tenant, platform_client):
    tenant = make_tenant()
    admin, cashier = platform_client(), platform_client("billing")
    url = f"{BASE}subscriptions/{tenant.subscription.pk}/"
    today = dt.date.today()
    payment = {"amount": "100.00", "currency": "BOB", "method": "transfer", "reference": uuid.uuid4().hex,
               "paid_on": str(today)}
    assert cashier.post(url + "payments/", {**payment, "reference": ""}, format="json").status_code == 400
    done = cashier.post(url + "payments/", payment, format="json")
    assert done.status_code == 201, done.json()
    assert cashier.post(url + "payments/", payment, format="json").json()["code"] == "duplicate_payment"
    assert len(cashier.get(url + "payments/").json()) == 1
    assert cashier.post(url + "suspend/", {"reason": "x"}, format="json").status_code == 403
    voided = cashier.post(f"{BASE}payments/{done.json()['id']}/void/", {"reason": "error de caja"}, format="json")
    assert voided.status_code == 200 and voided.json()["void_reason"] == "error de caja"

    assert admin.post(url + "suspend/", {}, format="json").status_code == 400
    assert admin.post(url + "suspend/", {"reason": "mora"}, format="json").json()["status"] == "suspended"
    assert admin.post(url + "suspend/", {"reason": "mora"}, format="json").json()["code"] == "invalid_transition"
    assert admin.post(url + "reactivate/", {"reason": "pagó"}, format="json").json()["status"] == "active"
    assert [s["id"] for s in admin.get(BASE + "subscriptions/?status=active").json()].count(str(tenant.subscription.pk)) <= 1

    Subscription.objects.filter(pk=tenant.subscription.pk).update(current_period_end=today - dt.timedelta(days=30))
    extended = admin.post(url + "grace-extension/", {"extra_days": 60, "reason": "acuerdo"}, format="json")
    assert extended.status_code == 200 and extended.json()["status"] == "grace"

    plan = admin.post(BASE + "plans/", _plan_body(limits={"max_branches": 1}), format="json").json()
    refused = admin.post(url + "change-plan/", {"plan_id": plan["id"]}, format="json")
    assert refused.status_code == 409 and refused.json()["code"] == "limit_reached"
    assert admin.post(url + "cancel/", {"reason": "cierre"}, format="json").json()["status"] == "cancelled"
    actions = {e["action"] for e in admin.get(f"{BASE}audit/?tenant_id={tenant.id}").json()}
    assert {"payment.register", "payment.void", "subscription.suspend", "grace.approve", "subscription.cancel"} <= actions


def test_politica_de_cobranza_y_errores_comunes(platform_client):
    client = platform_client()
    policy = next(p for p in client.get(BASE + "billing-policies/").json() if p["is_default"])
    url = f"{BASE}billing-policies/{policy['id']}/"
    try:
        r = client.patch(url, {"grace_days": 10, "is_default": False}, format="json")
        assert r.status_code == 200 and r.json()["grace_days"] == 10 and r.json()["is_default"] is True
        assert client.patch(url, {"grace_days": -1}, format="json").status_code == 400
    finally:
        client.patch(url, {"grace_days": 7}, format="json")
    assert client.get(f"{BASE}tenants/{uuid.uuid4()}/").status_code == 404
    assert client.get(f"{BASE}subscriptions/{uuid.uuid4()}/").status_code == 404
    assert client.get(f"{BASE}audit/?tenant_id=no-es-un-uuid").status_code == 400


def test_comando_para_crear_la_cuenta(monkeypatch):
    email = f"cli-{uuid.uuid4().hex[:8]}@ejemplo.test"
    monkeypatch.setattr("sys.stdin", StringIO(PASSWORD + "\n"))
    out = StringIO()
    call_command("create_platform_user", "--email", email, "--password-stdin", stdout=out)
    assert "otpauth://totp/" in out.getvalue() and PASSWORD not in out.getvalue()
    assert PlatformUser.objects.get(email=email).role == "superadmin"
