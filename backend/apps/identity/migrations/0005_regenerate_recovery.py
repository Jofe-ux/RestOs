"""Sustituir los códigos de respaldo de una cuenta con el segundo factor activo."""
from importlib import import_module

from django.db import migrations

_function = import_module("apps.identity.migrations.0002_auth_functions")._function


class Migration(migrations.Migration):
    dependencies = [("identity", "0004_security_functions")]

    operations = [
        migrations.RunSQL(
            _function(
                "set_recovery_codes",
                "p_identity_id uuid, p_recovery text[]",
                "boolean",
                "UPDATE public.identities SET mfa_recovery_hashes = p_recovery, updated_at = now() "
                "WHERE id = p_identity_id AND mfa_enabled; RETURN FOUND;",
                volatility="VOLATILE",
            )
        )
    ]
