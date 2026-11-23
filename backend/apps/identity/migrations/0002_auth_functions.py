"""Privilegios de plataforma y funciones ``auth.*`` (MODELO_MULTI_TENANT §5.0).

* ``restoos_auth`` (NOLOGIN) es dueño de las funciones y solo lee tablas de plataforma.
* El rol de aplicación solo puede EJECUTAR las funciones; no tiene privilegio alguno sobre ``identities``
  ni ``identity_memberships``.
* Endurecimiento: ``SECURITY DEFINER``, ``search_path`` fijo, nombres calificados, sin SQL dinámico.
* ``list_memberships`` y ``resolve_membership`` reciben el ``identity_id`` de la sesión del servidor.
"""
from django.db import migrations

FIXED = "SET search_path = pg_catalog, pg_temp"

PRIVILEGES = [
    # El search_path fijo de las funciones excluye public (donde vive citext): se busca por lower(texto).
    "CREATE UNIQUE INDEX identities_email_lower_uniq ON identities (lower(email::text))",
    "REVOKE ALL ON identities, identity_memberships FROM PUBLIC",
    "GRANT SELECT, INSERT, UPDATE ON identities TO restoos_platform",
    "GRANT SELECT, UPDATE, INSERT, DELETE ON identity_memberships TO restoos_platform",
    # restoos_auth: solo plataforma
    "GRANT SELECT ON identities TO restoos_auth",
    "GRANT UPDATE (failed_login_count, locked_until, last_login_at, updated_at) ON identities TO restoos_auth",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON identity_memberships TO restoos_auth",
    "GRANT SELECT (id, trade_name, status) ON tenants TO restoos_auth",
    "CREATE SCHEMA auth AUTHORIZATION restoos_owner",
    "GRANT USAGE ON SCHEMA auth TO restoos_app, restoos_auth",
    "GRANT CREATE ON SCHEMA auth TO restoos_auth",
    "REVOKE ALL ON SCHEMA auth FROM PUBLIC",
]


def _function(name: str, signature: str, returns: str, body: str, volatility: str = "STABLE") -> list[str]:
    qualified = f"auth.{name}({signature})"
    return [
        f"CREATE FUNCTION {qualified} RETURNS {returns} LANGUAGE plpgsql {volatility} SECURITY DEFINER {FIXED} "
        f"AS $fn$ BEGIN {body} END $fn$",
        f"ALTER FUNCTION {qualified} OWNER TO restoos_auth",
        f"REVOKE ALL ON FUNCTION {qualified} FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {qualified} TO restoos_app",
    ]


FUNCTIONS: list[str] = []
FUNCTIONS += _function(
    "get_credentials",
    "p_email text",
    "TABLE (identity_id uuid, password_hash text, status text, mfa_enabled boolean, locked_until timestamptz)",
    "RETURN QUERY SELECT i.id, i.password_hash::text, i.status::text, i.mfa_enabled, i.locked_until "
    "FROM public.identities i WHERE lower(i.email::text) = lower(p_email);",
)
FUNCTIONS += _function(
    "list_memberships",
    "p_identity_id uuid",
    "TABLE (membership_id uuid, tenant_id uuid, tenant_display_name text)",
    "RETURN QUERY SELECT m.membership_id, m.tenant_id, m.tenant_display_name::text "
    "FROM public.identity_memberships m JOIN public.tenants t ON t.id = m.tenant_id "
    "JOIN public.identities i ON i.id = m.identity_id "
    "WHERE m.identity_id = p_identity_id AND m.status = 'active' AND t.status = 'active' AND i.status = 'active' "
    "ORDER BY m.tenant_display_name, m.membership_id;",
)
FUNCTIONS += _function(
    "resolve_membership",
    "p_identity_id uuid, p_membership_id uuid",
    "TABLE (tenant_id uuid, status text)",
    "RETURN QUERY SELECT m.tenant_id, m.status::text FROM public.identity_memberships m "
    "JOIN public.tenants t ON t.id = m.tenant_id JOIN public.identities i ON i.id = m.identity_id "
    "WHERE m.identity_id = p_identity_id AND m.membership_id = p_membership_id "
    "AND m.status = 'active' AND t.status = 'active' AND i.status = 'active';",
)
FUNCTIONS += _function(
    "record_login_result",
    "p_identity_id uuid, p_success boolean, p_max_attempts integer, p_lock_minutes integer",
    "void",
    "IF p_success THEN "
    "UPDATE public.identities SET failed_login_count = 0, locked_until = NULL, last_login_at = now(), updated_at = now() "
    "WHERE id = p_identity_id; "
    "ELSE "
    "UPDATE public.identities SET failed_login_count = failed_login_count + 1, "
    "locked_until = CASE WHEN failed_login_count + 1 >= p_max_attempts "
    "THEN now() + make_interval(mins => p_lock_minutes) ELSE locked_until END, updated_at = now() "
    "WHERE id = p_identity_id; "
    "END IF;",
    volatility="VOLATILE",
)


class Migration(migrations.Migration):
    dependencies = [("identity", "0001_initial"), ("tenancy", "0002_integrity")]

    operations = [
        migrations.RunSQL(PRIVILEGES),
        migrations.RunSQL(FUNCTIONS),
    ]
