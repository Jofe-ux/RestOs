"""Segundo factor, recuperación de contraseña, revocación de sesiones e invitaciones de personal."""
import re
import time
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core.models import Membership, MembershipBranchRole, Role, RolePermission
from apps.identity import security, totp
from apps.identity import services as identity
from apps.identity.models import Identity
from apps.provisioning.models import AuthToken
from apps.tenancy.context import tenant_context

from .conftest import grant_role, sql_session

PASSWORD = "una-contrasena-larga-1"
NEW_PASSWORD = "otra-contrasena-larga-2"
API = "/api/v1/"


def _client(**kw):
    return APIClient(REMOTE_ADDR=f"10.3.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}", **kw)


def _identity():
    return identity.create_identity(f"{uuid.uuid4().hex[:10]}@ejemplo.test", PASSWORD)


def _link(owner_conn, tenant, ident, membership=None):
    membership = membership or tenant.membership
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(tenant.id)])
        owner_conn.execute("update memberships set identity_id = %s where id = %s", [ident.id, membership.id])
    return membership


def _login(client, email, password=PASSWORD, code=None):
    body = {"email": email, "password": password}
    if code is not None:
        body["code"] = code
    return client.post(API + "auth/login/", body, format="json")


def _code(secret, offset=0):
    return totp.code_at(secret, int(time.time() // totp.PERIOD) + offset)


def enroll(client):
    """Activa el segundo factor en la sesión del cliente. Devuelve ``(secreto, códigos de respaldo)``."""
    setup = client.post(API + "auth/mfa/setup/")
    assert setup.status_code == 200, setup.content
    secret = parse_qs(urlparse(setup.json()["uri"]).query)["secret"][0]
    confirmed = client.post(API + "auth/mfa/confirm/", {"code": _code(secret, -1)}, format="json")
    assert confirmed.status_code == 200, confirmed.content
    return secret, confirmed.json()["recovery_codes"]


def _enrolled():
    ident = _identity()
    client = _client()
    _login(client, ident.email)
    secret, codes = enroll(client)
    return ident, secret, codes, client


# ------------------------------------------------------------------ segundo factor
def test_activar_exige_confirmar_un_codigo_y_guarda_cifrado():
    ident = _identity()
    client = _client()
    assert client.post(API + "auth/mfa/setup/").status_code in (401, 403)  # sin sesión
    _login(client, ident.email)
    assert client.get(API + "auth/mfa/").json() == {"enabled": False, "recovery_left": 0}
    setup = client.post(API + "auth/mfa/setup/").json()
    wrong = "000000" if _code(setup["secret"]) != "000000" else "111111"
    assert client.post(API + "auth/mfa/confirm/", {"code": wrong}, format="json").status_code == 400
    assert not Identity.objects.get(pk=ident.pk).mfa_enabled
    done = client.post(API + "auth/mfa/confirm/", {"code": _code(setup["secret"])}, format="json").json()
    stored = Identity.objects.get(pk=ident.pk)
    assert stored.mfa_enabled and setup["secret"] not in stored.mfa_secret_enc
    assert len(done["recovery_codes"]) == 10
    assert not [c for c in done["recovery_codes"] if c.replace("-", "") in str(stored.mfa_recovery_hashes)]
    assert client.post(API + "auth/mfa/setup/").status_code == 409


def test_login_con_segundo_factor():
    ident, secret, _, _ = _enrolled()
    client = _client()
    assert _login(client, ident.email).json()["code"] == "mfa_required"
    assert _login(client, ident.email, code="123").json()["code"] == "mfa_invalid"
    assert not client.get(API + "auth/session/").json()["authenticated"]
    code = _code(secret)
    assert _login(client, ident.email, code=code).status_code == 200
    assert _login(_client(), ident.email, code=code).status_code == 401  # el mismo código no vale dos veces


def test_contrasena_erronea_no_revela_que_hay_segundo_factor():
    ident, secret, _, _ = _enrolled()
    r = _login(_client(), ident.email, "incorrecta-incorrecta", _code(secret))
    assert r.json()["code"] == "invalid_credentials"


def test_codigos_erroneos_bloquean_la_cuenta():
    ident, secret, _, _ = _enrolled()
    for _ in range(5):
        assert _login(_client(), ident.email, code="abcdef").status_code == 401
        _login(_client(), ident.email)  # pedir el código no reinicia el contador
    assert _login(_client(), ident.email, code=_code(secret)).status_code == 401
    assert Identity.objects.get(pk=ident.pk).locked_until > timezone.now()


def test_codigo_de_respaldo_es_de_un_solo_uso():
    ident, _, codes, _ = _enrolled()
    used = codes[0].lower().replace("-", " ")  # se tolera el formato
    assert _login(_client(), ident.email, code=used).status_code == 200
    assert _login(_client(), ident.email, code=codes[0]).status_code == 401
    assert security.get(ident.pk).recovery_left == 9


def test_desactivar_pide_contrasena_y_codigo():
    ident, secret, codes, client = _enrolled()
    url = API + "auth/mfa/disable/"
    assert client.post(url, {"password": "incorrecta-incorrecta", "code": codes[1]}, format="json").status_code == 400
    assert client.post(url, {"password": PASSWORD, "code": "000"}, format="json").status_code == 400
    assert client.post(url, {"password": PASSWORD, "code": codes[2]}, format="json").status_code == 204
    stored = Identity.objects.get(pk=ident.pk)
    assert not stored.mfa_enabled and stored.mfa_secret_enc == ""
    assert _login(_client(), ident.email).status_code == 200


@pytest.mark.parametrize("role, required", [("PRO", True), ("ADM", True), ("GER", False), ("CON", False)])
def test_propietario_y_administrador_sin_segundo_factor_no_administran(role, required, make_tenant, owner_conn):
    tenant = make_tenant(role=role, branches=1)  # con varias sucursales haría falta X-Branch-Id
    ident = _identity()
    _link(owner_conn, tenant, ident)
    client = _client()
    _login(client, ident.email)
    client.post(API + "auth/select/", {"membership_id": str(tenant.membership.id)}, format="json")
    me = client.get(API + "me/").json()
    assert me["mfa_enrollment_required"] is required
    assert (me["permissions"] == []) is required
    if required:
        assert client.get(API + "employees/").status_code == 403
        enroll(client)  # se activa sin salir de la sesión del restaurante
        assert client.get(API + "me/").json()["mfa_enrollment_required"] is False
        assert client.get(API + "employees/").status_code == 200


def test_la_exigencia_se_puede_desactivar_por_ajuste(make_tenant, owner_conn):
    tenant = make_tenant()
    ident = _identity()
    _link(owner_conn, tenant, ident)
    client = _client()
    _login(client, ident.email)
    client.post(API + "auth/select/", {"membership_id": str(tenant.membership.id)}, format="json")
    with override_settings(MFA_REQUIRED_FOR_ADMINS=False):
        assert client.get(API + "employees/").status_code == 200


def test_la_aplicacion_solo_cambia_la_seguridad_por_funciones():
    for stmt in ("update identities set mfa_enabled = false", "update identities set password_hash = 'x'",
                 "select mfa_secret_enc from identities", "insert into auth_tokens (id) values (gen_random_uuid())"):
        with sql_session("app") as cur:
            with pytest.raises(Exception, match="permission denied"):
                cur.execute(stmt)


# ------------------------------------------------------------------ recuperación de contraseña
def _forgot(email, client=None):
    return (client or _client()).post(API + "auth/password/forgot/", {"email": email}, format="json")


def _token():
    return re.search(r"#token=(\S+)", mail.outbox[-1].body).group(1)


def _reset(token, password=NEW_PASSWORD):
    return _client().post(API + "auth/password/reset/", {"token": token, "password": password}, format="json")


def test_la_recuperacion_responde_igual_exista_o_no_la_cuenta():
    ident, disabled = _identity(), _identity()
    Identity.objects.filter(pk=disabled.pk).update(status="disabled")
    mail.outbox.clear()
    responses = [_forgot(ident.email), _forgot("nadie@ejemplo.test"), _forgot(disabled.email), _forgot("no-es-correo")]
    assert {r.status_code for r in responses} == {204}
    assert [m.to for m in mail.outbox] == [[ident.email]]
    _forgot(ident.email)  # dentro de los dos minutos: no se envía otro
    assert len(mail.outbox) == 1


def test_restablecer_cambia_la_contrasena_cierra_sesiones_y_conserva_el_segundo_factor():
    ident, secret, _, open_session = _enrolled()
    Identity.objects.filter(pk=ident.pk).update(failed_login_count=4, locked_until=timezone.now() + timedelta(minutes=5))
    mail.outbox.clear()
    _forgot(ident.email.upper())
    token = _token()
    assert not AuthToken.objects.filter(token_hash=token).exists()
    assert open_session.get(API + "auth/session/").json()["authenticated"]
    assert _reset(token, "corta").status_code == 400
    assert _reset(token).status_code == 204
    assert _reset(token).status_code == 400  # un solo uso
    assert not open_session.get(API + "auth/session/").json()["authenticated"]
    assert _login(_client(), ident.email, PASSWORD).status_code == 401
    assert _login(_client(), ident.email, NEW_PASSWORD).json()["code"] == "mfa_required"
    assert _login(_client(), ident.email, NEW_PASSWORD, _code(secret)).status_code == 200


def test_el_enlace_vence_y_uno_nuevo_anula_al_anterior():
    ident = _identity()
    mail.outbox.clear()
    _forgot(ident.email)
    first = _token()
    AuthToken.objects.filter(identity_id=ident.pk).update(created_at=timezone.now() - timedelta(minutes=3))
    _forgot(ident.email)
    second = _token()
    assert _reset(first).status_code == 400
    AuthToken.objects.filter(identity_id=ident.pk, used_at__isnull=True).update(expires_at=timezone.now())
    assert _reset(second).status_code == 400


def test_cambiar_la_contrasena_cierra_la_sesion_del_restaurante(make_tenant, owner_conn):
    tenant = make_tenant(role="MES")
    ident = _identity()
    _link(owner_conn, tenant, ident)
    client = _client()
    _login(client, ident.email)
    client.post(API + "auth/select/", {"membership_id": str(tenant.membership.id)}, format="json")
    assert client.get(API + "branches/").status_code == 200
    mail.outbox.clear()
    _forgot(ident.email)
    _reset(_token())
    assert client.get(API + "branches/").status_code == 401


# ------------------------------------------------------------------ invitaciones de personal
def _invite(client, tenant, role="CON", email=None, branch=None, capture=None):
    email = email or f"{uuid.uuid4().hex[:8]}@ejemplo.test"
    body = {"full_name": "Persona Invitada", "email": email, "role": role,
            "branch_id": str((branch or tenant.branches[0]).id)}
    return client.post(API + "employees/invitations/", body, format="json"), email


def _with_roles(tenant, *roles):
    with tenant_context(tenant.id):
        for code in roles:
            from apps.core.catalog import ROLES, defaults_for

            role, created = Role.objects.get_or_create(base_code=code, defaults={"name": ROLES[code]})
            if created:
                for permission in defaults_for(code):
                    RolePermission.objects.create(role=role, permission_id=permission)


def test_invitar_activar_e_ingresar(make_tenant, api_client_for):
    tenant = make_tenant("Con Invitados")
    _with_roles(tenant, "CON")
    mail.outbox.clear()
    response, email = _invite(api_client_for(tenant), tenant, "CON", "Contadora@Ejemplo.TEST")
    assert response.status_code == 201, response.content
    assert [m.to for m in mail.outbox] == [["contadora@ejemplo.test"]]
    with tenant_context(tenant.id):
        member = Membership.objects.get(pk=response.json()["id"])
        assert member.status == "invited" and MembershipBranchRole.objects.get(membership=member).role.base_code == "CON"
        assert AuditLog.objects.filter(action="employee.invite").count() == 1
    client = _client()
    assert client.post(API + "auth/invitations/accept/", {"token": _token(), "password": PASSWORD},
                       format="json").status_code == 204
    options = _login(client, email.lower()).json()["memberships"]
    assert [m["name"] for m in options] == ["Con Invitados"]
    assert client.post(API + "auth/select/", {"membership_id": options[0]["membership_id"]}, format="json").status_code == 200
    assert client.get(API + "me/").json()["roles"] == ["CON"]


def test_reenviar_anula_el_enlace_anterior(make_tenant, api_client_for):
    tenant = make_tenant()
    _with_roles(tenant, "GER")
    admin = api_client_for(tenant)
    mail.outbox.clear()
    created, _ = _invite(admin, tenant, "GER")
    first = _token()
    member = created.json()["id"]
    assert admin.post(f"{API}employees/{member}/invitation/").status_code == 204
    second = _token()
    accept = lambda t: _client().post(API + "auth/invitations/accept/", {"token": t, "password": PASSWORD}, format="json")  # noqa: E731
    assert accept(first).status_code == 400
    assert accept(second).status_code == 204
    assert admin.post(f"{API}employees/{member}/invitation/").json()["code"] == "not_pending"


def test_no_se_invita_dos_veces_el_mismo_correo(make_tenant, api_client_for):
    tenant = make_tenant()
    _with_roles(tenant, "GER")
    admin = api_client_for(tenant)
    _, email = _invite(admin, tenant, "GER")
    again, _ = _invite(admin, tenant, "GER", email.upper())
    assert again.status_code == 409 and again.json()["code"] == "already_member"


def test_canjear_con_una_identidad_que_ya_es_miembro_no_falla_ni_duplica(make_tenant, api_client_for, owner_conn):
    tenant = make_tenant()
    _with_roles(tenant, "GER")
    ident = _identity()
    _link(owner_conn, tenant, ident)  # ya es miembro, sin correo de invitación registrado
    mail.outbox.clear()
    _invite(api_client_for(tenant), tenant, "GER", ident.email)
    r = _client().post(API + "auth/invitations/accept/", {"token": _token(), "password": PASSWORD}, format="json")
    assert r.status_code == 400
    assert len(identity.list_memberships(ident.pk)) == 1


@pytest.mark.parametrize(
    "actor, role, allowed",
    [("PRO", "PRO", True), ("PRO", "ADM", True), ("ADM", "ADM", True), ("ADM", "PRO", False), ("ENC", "MES", True),
     ("ENC", "GER", False), ("ENC", "ADM", False)],
)
def test_quien_puede_invitar_cada_rol(actor, role, allowed, make_tenant, api_client_for):
    tenant = make_tenant(role=actor, branches=1)
    _with_roles(tenant, role)
    response, _ = _invite(api_client_for(tenant), tenant, role)
    assert response.status_code == (201 if allowed else 403), response.content


def test_un_mesero_no_invita_y_un_pendiente_no_se_activa_a_mano(make_tenant, api_client_for):
    tenant = make_tenant()
    _with_roles(tenant, "MES")
    admin = api_client_for(tenant)
    created, _ = _invite(admin, tenant, "MES")
    member_id = created.json()["id"]
    r = admin.put(f"{API}employees/{member_id}/status/", {"active": True}, format="json")
    assert r.status_code == 403
    with tenant_context(tenant.id):
        waiter = Membership.objects.create(display_name="Mesero", status="active")
        grant_role(waiter, "MES", [tenant.branches[0]])
    assert _invite(api_client_for(tenant, waiter), tenant, "MES")[0].status_code == 403


def test_la_invitacion_de_otro_restaurante_no_se_puede_reenviar(make_tenant, api_client_for):
    a, b = make_tenant("A"), make_tenant("B")
    _with_roles(b, "GER")
    created, _ = _invite(api_client_for(b), b, "GER")
    member = created.json()["id"]
    assert api_client_for(a).post(f"{API}employees/{member}/invitation/").status_code == 404
    with sql_session("app", a.id) as cur:  # ni llamando a la función directamente
        cur.execute("select auth.create_invitation(%s, %s)", [member, "x" * 64])
        assert cur.fetchone()[0] is None
    with sql_session("app") as cur:
        cur.execute("select auth.create_invitation(%s, %s)", [member, "y" * 64])
        assert cur.fetchone()[0] is None


# ------------------------------------------------------------------ recuperación del segundo factor
def test_codigos_de_respaldo_nuevos_anulan_los_anteriores():
    ident, secret, old, client = _enrolled()
    url = API + "auth/mfa/recovery-codes/"
    assert client.post(url, {"code": old[0]}, format="json").status_code == 400  # exige la aplicación
    fresh = client.post(url, {"code": _code(secret)}, format="json")
    assert fresh.status_code == 200 and len(fresh.json()["recovery_codes"]) == 10
    assert _login(_client(), ident.email, code=old[1]).status_code == 401
    assert _login(_client(), ident.email, code=fresh.json()["recovery_codes"][0]).status_code == 200


def _staff_client(role="superadmin"):
    from apps.platform_admin import services as platform

    email = f"{role}-{uuid.uuid4().hex[:8]}@ejemplo.test"
    _, uri = platform.create_user(email, "contrasena-de-plataforma-1", role, actor="pruebas")
    secret = parse_qs(urlparse(uri).query)["secret"][0]
    client = _client()
    login = {"email": email, "password": "contrasena-de-plataforma-1", "code": _code(secret)}
    assert client.post(API + "platform/auth/login/", login, format="json").status_code == 200
    client.email, client.secret = email, secret
    return client


def test_la_plataforma_restablece_el_segundo_factor_con_motivo_auditoria_y_aviso(django_capture_on_commit_callbacks):
    from apps.billing.models import PlatformAuditLog

    ident, _, _, open_session = _enrolled()
    staff = _staff_client()
    url = API + "platform/identities/reset-second-factor/"
    assert staff.post(url, {"email": ident.email, "reason": "corto"}, format="json").status_code == 400
    assert staff.post(url, {"email": "nadie@ejemplo.test", "reason": "llamada verificada"}, format="json").status_code == 404
    mail.outbox.clear()
    done = staff.post(url, {"email": ident.email, "reason": "Llamada verificada al telefono registrado"}, format="json")
    assert done.status_code == 204
    assert [m.to for m in mail.outbox] == [[ident.email]]
    stored = Identity.objects.get(pk=ident.pk)
    assert not stored.mfa_enabled and stored.mfa_recovery_hashes is None
    assert not open_session.get(API + "auth/session/").json()["authenticated"]
    assert _login(_client(), ident.email).status_code == 200  # solo con la contraseña
    entry = PlatformAuditLog.objects.get(action="identity.reset_second_factor", details__email=ident.email)
    assert entry.actor == f"platform:{staff.email}" and "Llamada" in entry.reason


@pytest.mark.parametrize("role", ["billing", "support", "auditor"])
def test_solo_el_superadministrador_restablece(role):
    ident, _, _, _ = _enrolled()
    r = _staff_client(role).post(
        API + "platform/identities/reset-second-factor/",
        {"email": ident.email, "reason": "motivo suficientemente largo"}, format="json",
    )
    assert r.status_code == 403
    assert Identity.objects.get(pk=ident.pk).mfa_enabled


def test_restablecer_el_segundo_factor_de_la_plataforma_por_consola():
    from io import StringIO

    from django.core.management import call_command

    from apps.platform_admin.models import PlatformUser

    staff = _staff_client()
    out = StringIO()
    call_command("reset_platform_second_factor", "--email", staff.email, "--reason", "equipo perdido", stdout=out)
    new_secret = parse_qs(urlparse(out.getvalue().strip().splitlines()[-1]).query)["secret"][0]
    assert new_secret != staff.secret
    assert staff.get(API + "platform/auth/me/").status_code in (401, 403)
    login = {"email": staff.email, "password": "contrasena-de-plataforma-1", "code": _code(new_secret)}
    assert _client().post(API + "platform/auth/login/", login, format="json").status_code == 200
    assert PlatformUser.objects.get(email=staff.email).session_version == 2
