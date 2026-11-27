"""La siembra también concede a cada rol base sus permisos por defecto.

Los identificadores de los roles se generan dentro de la función: ``restoos_provisioner`` sigue sin poder
leer tablas de negocio. Su lista permitida crece con ``EXTRA_GRANTS`` (ISO-23).
"""
from importlib import import_module

from django.db import migrations

_previous = import_module("apps.provisioning.migrations.0002_seed_and_invitations")

EXTRA_GRANTS = {"permissions": ("SELECT",), "role_permissions": ("INSERT",)}


def _replace(sql: str, old: str, new: str) -> str:
    if sql.count(old) != 1:
        raise RuntimeError(f"La función de siembra cambió: no se encuentra {old!r}")
    return sql.replace(old, new)


sql = _previous.SEED
sql = _replace(sql, "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")
sql = _replace(sql, "    v_owner_role uuid := gen_random_uuid();\n", "    v_roles jsonb;\n    v_owner_role uuid;\n")
start = sql.index("    INSERT INTO public.roles")
end = sql.index("    IF v_fail = 'roles' THEN")
sql = sql[:start] + """    SELECT jsonb_object_agg(c.code, gen_random_uuid()) INTO v_roles
    FROM unnest(ARRAY['PRO','ADM','GER','ENC','MES','COC','CAJ','REC','INV','COM','DEL','CON','AUD']) AS c(code);
    v_owner_role := (v_roles ->> 'PRO')::uuid;
    INSERT INTO public.roles (id, tenant_id, created_at, updated_at, name, base_code, is_system, is_locked)
    SELECT (v_roles ->> r.code)::uuid, p_tenant_id, v_now, v_now, r.name, r.code, true, r.code = 'PRO'
    FROM (VALUES ('PRO', 'Propietario'), ('ADM', 'Administrador'), ('GER', 'Gerente / Supervisor'),
                 ('ENC', 'Encargado de sucursal'), ('MES', 'Mesero'), ('COC', 'Cocina'), ('CAJ', 'Cajero'),
                 ('REC', 'Recepcionista'), ('INV', 'Encargado de inventario'), ('COM', 'Encargado de compras'),
                 ('DEL', 'Encargado de delivery'), ('CON', 'Contador'), ('AUD', 'Auditor')) AS r(code, name);

    INSERT INTO public.role_permissions (id, tenant_id, created_at, updated_at, role_id, permission_code, limit_value)
    SELECT gen_random_uuid(), p_tenant_id, v_now, v_now, m.value::uuid, p.code, NULL
    FROM public.permissions p JOIN jsonb_each_text(v_roles) AS m ON m.key = ANY (p.default_roles);
""" + sql[end:]


class Migration(migrations.Migration):
    dependencies = [("provisioning", "0002_seed_and_invitations"), ("core", "0005_seed_permissions")]

    operations = [
        migrations.RunSQL([f"GRANT {', '.join(p)} ON {t} TO restoos_provisioner" for t, p in EXTRA_GRANTS.items()]),
        migrations.RunSQL([(sql, None)]),
    ]
