"""Vínculo membresía–identidad y su índice de plataforma (MODELO_DATOS §3, MODELO_MULTI_TENANT §5.0).

* ``memberships.identity_id`` es una columna SIN modelo Django y el rol de aplicación NO puede escribirla:
  solo la fijan funciones ``SECURITY DEFINER`` de provisionamiento/invitaciones (siguientes bloques). Así un
  administrador de tenant no puede vincular una identidad ajena a su restaurante.
* Por eso los privilegios de INSERT/UPDATE de ``memberships`` pasan a nivel de columna. Toda columna nueva de
  ``memberships`` debe concederse explícitamente en su migración.
* Un trigger ``SECURITY DEFINER`` (dueño ``restoos_auth``) mantiene ``identity_memberships``.
"""
from django.db import migrations

COLUMNS = '"id", "tenant_id", "created_at", "updated_at", "display_name", "status"'
UPDATABLE = '"tenant_id", "created_at", "display_name", "status", "updated_at"'  # Model.save() actualiza todas las columnas del modelo

SQL = [
    "ALTER TABLE memberships ADD COLUMN identity_id uuid NULL REFERENCES identities (id)",
    "CREATE UNIQUE INDEX memberships_tenant_identity_uniq ON memberships (tenant_id, identity_id) WHERE identity_id IS NOT NULL",
    "REVOKE INSERT, UPDATE ON memberships FROM restoos_app",
    f"GRANT INSERT ({COLUMNS}) ON memberships TO restoos_app",
    f"GRANT UPDATE ({UPDATABLE}) ON memberships TO restoos_app",
    """
    CREATE FUNCTION auth.sync_identity_membership() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
    BEGIN
      IF NEW.identity_id IS NULL THEN
        DELETE FROM public.identity_memberships WHERE membership_id = NEW.id;
        RETURN NULL;
      END IF;
      INSERT INTO public.identity_memberships
        (id, identity_id, membership_id, tenant_id, tenant_display_name, status, updated_at)
      SELECT gen_random_uuid(), NEW.identity_id, NEW.id, NEW.tenant_id, t.trade_name, NEW.status, now()
      FROM public.tenants t WHERE t.id = NEW.tenant_id
      ON CONFLICT (membership_id) DO UPDATE SET
        identity_id = EXCLUDED.identity_id, tenant_id = EXCLUDED.tenant_id,
        tenant_display_name = EXCLUDED.tenant_display_name, status = EXCLUDED.status, updated_at = now();
      RETURN NULL;
    END $fn$
    """,
    "ALTER FUNCTION auth.sync_identity_membership() OWNER TO restoos_auth",
    "REVOKE ALL ON FUNCTION auth.sync_identity_membership() FROM PUBLIC",
    "CREATE TRIGGER memberships_sync_identity AFTER INSERT OR UPDATE ON memberships "
    "FOR EACH ROW EXECUTE FUNCTION auth.sync_identity_membership()",
]


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial"), ("identity", "0002_auth_functions")]
    operations = [migrations.RunSQL(SQL)]
