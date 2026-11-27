"""Vuelca el catálogo de permisos y concede los permisos base a los roles de restaurantes ya existentes."""
from django.db import migrations

from apps.core.catalog import PERMISSIONS

BACKFILL = """
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT id FROM tenants LOOP
    PERFORM set_config('app.tenant_id', t.id::text, true);
    INSERT INTO role_permissions (id, tenant_id, created_at, updated_at, role_id, permission_code, limit_value)
    SELECT gen_random_uuid(), r.tenant_id, now(), now(), r.id, p.code, NULL
    FROM roles r JOIN permissions p ON r.base_code = ANY (p.default_roles)
    WHERE r.tenant_id = t.id
    ON CONFLICT DO NOTHING;
  END LOOP;
  PERFORM set_config('app.tenant_id', '', true);
END $$
"""


def sync_catalog(apps, schema_editor):
    model = apps.get_model("core", "Permission")
    alias = schema_editor.connection.alias
    for code, roles in PERMISSIONS.items():
        model.objects.using(alias).update_or_create(code=code, defaults={"default_roles": sorted(roles)})


class Migration(migrations.Migration):
    dependencies = [("core", "0004_permissions")]
    operations = [
        migrations.RunPython(sync_catalog, migrations.RunPython.noop),
        migrations.RunSQL([(BACKFILL, None)]),
    ]
