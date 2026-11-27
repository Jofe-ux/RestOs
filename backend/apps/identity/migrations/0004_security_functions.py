"""Segundo factor y revocación de sesiones: funciones ``auth.*`` (dueño ``restoos_auth``, endurecidas).

La aplicación sigue sin privilegios sobre ``identities``. Todas reciben el ``identity_id`` de la sesión
del servidor, nunca del cliente.
"""
from importlib import import_module

from django.db import migrations

_function = import_module("apps.identity.migrations.0002_auth_functions")._function

PRIVILEGES = [
    "GRANT UPDATE (mfa_secret_enc, mfa_enabled, mfa_last_step, mfa_recovery_hashes, session_version, "
    "password_hash, password_changed_at) ON identities TO restoos_auth",
]

FUNCTIONS: list[str] = []
FUNCTIONS += _function(
    "get_security",
    "p_identity_id uuid",
    "TABLE (email text, password_hash text, status text, mfa_enabled boolean, mfa_secret_enc text, "
    "mfa_last_step bigint, session_version integer, recovery_left integer, locked_until timestamptz)",
    "RETURN QUERY SELECT i.email::text, i.password_hash::text, i.status::text, i.mfa_enabled, i.mfa_secret_enc::text, "
    "i.mfa_last_step, i.session_version, coalesce(cardinality(i.mfa_recovery_hashes), 0), i.locked_until "
    "FROM public.identities i WHERE i.id = p_identity_id;",
)
# Guarda un secreto PENDIENTE; nunca sustituye uno ya activo.
FUNCTIONS += _function(
    "start_mfa",
    "p_identity_id uuid, p_secret_enc text",
    "boolean",
    "UPDATE public.identities SET mfa_secret_enc = p_secret_enc, updated_at = now() "
    "WHERE id = p_identity_id AND NOT mfa_enabled AND status = 'active'; RETURN FOUND;",
    volatility="VOLATILE",
)
FUNCTIONS += _function(
    "enable_mfa",
    "p_identity_id uuid, p_step bigint, p_recovery text[]",
    "boolean",
    "UPDATE public.identities SET mfa_enabled = true, mfa_last_step = p_step, mfa_recovery_hashes = p_recovery, "
    "updated_at = now() WHERE id = p_identity_id AND NOT mfa_enabled AND mfa_secret_enc <> ''; RETURN FOUND;",
    volatility="VOLATILE",
)
# Atómica: dos usos simultáneos del mismo código no pasan ambos.
FUNCTIONS += _function(
    "consume_totp_step",
    "p_identity_id uuid, p_step bigint",
    "boolean",
    "UPDATE public.identities SET mfa_last_step = p_step, updated_at = now() "
    "WHERE id = p_identity_id AND mfa_enabled AND mfa_last_step < p_step; RETURN FOUND;",
    volatility="VOLATILE",
)
FUNCTIONS += _function(
    "consume_recovery_code",
    "p_identity_id uuid, p_hash text",
    "boolean",
    "UPDATE public.identities SET mfa_recovery_hashes = array_remove(mfa_recovery_hashes, p_hash::varchar), "
    "updated_at = now() WHERE id = p_identity_id AND mfa_enabled AND p_hash::varchar = ANY (mfa_recovery_hashes); "
    "RETURN FOUND;",
    volatility="VOLATILE",
)
FUNCTIONS += _function(
    "disable_mfa",
    "p_identity_id uuid",
    "void",
    "UPDATE public.identities SET mfa_enabled = false, mfa_secret_enc = '', mfa_last_step = 0, "
    "mfa_recovery_hashes = NULL, updated_at = now() WHERE id = p_identity_id;",
    volatility="VOLATILE",
)


class Migration(migrations.Migration):
    dependencies = [("identity", "0003_security_columns")]
    operations = [migrations.RunSQL(PRIVILEGES), migrations.RunSQL(FUNCTIONS)]
