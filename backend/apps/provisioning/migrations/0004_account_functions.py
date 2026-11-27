"""Recuperación de contraseña e invitaciones de personal (SEGURIDAD §2.2).

* ``auth.create_recovery`` / ``auth.reset_password`` (dueño ``restoos_auth``, solo tablas de plataforma).
* ``auth.create_invitation`` (dueño ``restoos_invitations``): solo para una membresía invitada DEL TENANT
  DEL CONTEXTO (RLS), nunca fija el contexto.
* ``auth.accept_invitation`` deja de fallar si la identidad ya es miembro de ese restaurante.
"""
from importlib import import_module

from django.db import migrations

_function = import_module("apps.identity.migrations.0002_auth_functions")._function
_seed = import_module("apps.provisioning.migrations.0002_seed_and_invitations")

PRIVILEGES = [
    "GRANT SELECT, INSERT ON auth_tokens TO restoos_auth",
    "GRANT UPDATE (used_at, updated_at) ON auth_tokens TO restoos_auth",
    "GRANT INSERT ON auth_tokens TO restoos_invitations",
]

FUNCTIONS: list[str] = []
# Devuelve true solo si se debe enviar el correo. La API responde igual en ambos casos.
FUNCTIONS += _function(
    "create_recovery",
    "p_email text, p_token_hash text",
    "boolean",
    "DECLARE_BODY",
    volatility="VOLATILE",
)
FUNCTIONS[0] = FUNCTIONS[0].replace(
    "AS $fn$ BEGIN DECLARE_BODY END $fn$",
    "AS $fn$ DECLARE v_id uuid; BEGIN "
    "SELECT i.id INTO v_id FROM public.identities i WHERE lower(i.email::text) = lower(p_email) AND i.status = 'active' "
    "FOR UPDATE; "
    "IF v_id IS NULL THEN RETURN false; END IF; "
    # un correo cada dos minutos como máximo: evita usar el servicio para inundar un buzón
    "IF EXISTS (SELECT 1 FROM public.auth_tokens a WHERE a.identity_id = v_id AND a.kind = 'recovery' "
    "AND a.created_at > now() - interval '2 minutes') THEN RETURN false; END IF; "
    "UPDATE public.auth_tokens SET used_at = now(), updated_at = now() "
    "WHERE identity_id = v_id AND kind = 'recovery' AND used_at IS NULL; "
    "INSERT INTO public.auth_tokens (id, kind, identity_id, tenant_id, membership_id, email, token_hash, expires_at, "
    "used_at, created_at, updated_at) VALUES (gen_random_uuid(), 'recovery', v_id, NULL, NULL, lower(p_email), "
    "p_token_hash, now() + interval '30 minutes', NULL, now(), now()); "
    "RETURN true; END $fn$",
)

RESET = _function("reset_password", "p_token_hash text, p_password_hash text", "boolean", "DECLARE_BODY", volatility="VOLATILE")
RESET[0] = RESET[0].replace(
    "AS $fn$ BEGIN DECLARE_BODY END $fn$",
    "AS $fn$ DECLARE v_identity uuid; BEGIN "
    "SELECT a.identity_id INTO v_identity FROM public.auth_tokens a "
    "WHERE a.token_hash = p_token_hash AND a.kind = 'recovery' AND a.used_at IS NULL AND a.expires_at > now() "
    "FOR UPDATE; "
    "IF v_identity IS NULL THEN RETURN false; END IF; "
    # cambiar la contraseña cierra todas las sesiones; el segundo factor se conserva
    "UPDATE public.identities SET password_hash = p_password_hash, password_changed_at = now(), "
    "session_version = session_version + 1, failed_login_count = 0, locked_until = NULL, updated_at = now() "
    "WHERE id = v_identity AND status = 'active'; "
    "IF NOT FOUND THEN RETURN false; END IF; "
    "UPDATE public.auth_tokens SET used_at = now(), updated_at = now() "
    "WHERE identity_id = v_identity AND kind = 'recovery' AND used_at IS NULL; "
    "RETURN true; END $fn$",
)

INVITE_SIGNATURE = "auth.create_invitation(uuid, text)"
INVITE = f"""
CREATE FUNCTION {INVITE_SIGNATURE.replace('(uuid, text)', '(p_membership_id uuid, p_token_hash text)')} RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY DEFINER {_seed.FIXED} AS $fn$
DECLARE
    v_tenant uuid := public.current_tenant_id();
    v_email text;
BEGIN
    IF v_tenant IS NULL THEN RETURN NULL; END IF;
    SELECT m.invited_email INTO v_email FROM public.memberships m
    WHERE m.id = p_membership_id AND m.tenant_id = v_tenant AND m.status = 'invited' AND m.identity_id IS NULL;
    IF v_email IS NULL THEN RETURN NULL; END IF;
    -- un enlace nuevo deja sin valor a los anteriores
    UPDATE public.auth_tokens SET used_at = now(), updated_at = now()
    WHERE membership_id = p_membership_id AND kind = 'invite' AND used_at IS NULL;
    INSERT INTO public.auth_tokens (id, kind, identity_id, tenant_id, membership_id, email, token_hash, expires_at,
                                    used_at, created_at, updated_at)
    VALUES (gen_random_uuid(), 'invite', NULL, v_tenant, p_membership_id, lower(v_email), p_token_hash,
            now() + interval '7 days', NULL, now(), now());
    RETURN lower(v_email);
END $fn$
"""


def _accept_sql() -> str:
    old = "        IF v_identity_status = 'active' THEN\n"
    sql = _seed.ACCEPT
    if sql.count(old) != 1 or sql.count("CREATE FUNCTION") != 1:
        raise RuntimeError("La función de canje cambió: revisa esta migración")
    return sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION").replace(
        old,
        "        IF v_identity_status = 'active' AND NOT EXISTS (\n"
        "            SELECT 1 FROM public.memberships o WHERE o.identity_id = v_identity\n"
        "        ) THEN\n",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("provisioning", "0003_seed_role_permissions"),
        ("identity", "0004_security_functions"),
        ("core", "0007_invited_columns"),
    ]

    operations = [
        migrations.RunSQL(PRIVILEGES),
        migrations.RunSQL([(statement, None) for statement in FUNCTIONS + RESET]),
        migrations.RunSQL([(INVITE, None), *_seed._owned(INVITE_SIGNATURE, "restoos_invitations", "restoos_app")]),
        migrations.RunSQL([(_accept_sql(), None)]),
    ]
