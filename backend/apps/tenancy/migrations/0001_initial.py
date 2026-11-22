import uuid

from django.db import migrations, models

import apps.tenancy.base


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Tenant",
            fields=[
                ("id", models.UUIDField(default=apps.tenancy.base.new_uuid, editable=False, primary_key=True, serialize=False)),
                ("slug", models.SlugField(unique=True)),
                ("trade_name", models.CharField(max_length=160)),
                ("legal_name", models.CharField(blank=True, max_length=200)),
                ("currency", models.CharField(default="BOB", max_length=3)),
                ("timezone", models.CharField(default="America/La_Paz", max_length=64)),
                ("locale", models.CharField(default="es", max_length=8)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("provisioning", "Provisioning"),
                            ("active", "Active"),
                            ("failed_provisioning", "Failed"),
                            ("closed", "Closed"),
                        ],
                        default="provisioning",
                        max_length=24,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "tenants"},
        ),
        migrations.RunSQL(
            sql=[
                # Función que lee el contexto de tenant de la transacción. Sin contexto devuelve NULL
                # y la comparación `tenant_id = NULL` no es verdadera: RLS no devuelve filas.
                """
                CREATE FUNCTION current_tenant_id() RETURNS uuid
                LANGUAGE sql STABLE PARALLEL SAFE
                AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$
                """,
                "REVOKE ALL ON FUNCTION current_tenant_id() FROM PUBLIC",
                "GRANT EXECUTE ON FUNCTION current_tenant_id() TO restoos_app, restoos_platform, restoos_provisioner, restoos_auth",
                # Tabla de plataforma: solo restoos_platform. El rol de aplicación NO tiene privilegios.
                "REVOKE ALL ON tenants FROM PUBLIC",
                "GRANT SELECT, INSERT, UPDATE ON tenants TO restoos_platform",
                # Lo único que el tenant puede ver de la plataforma sobre sí mismo.
                """
                CREATE VIEW tenant_self_view WITH (security_barrier = true) AS
                SELECT id, slug, trade_name, currency, timezone, locale, status
                FROM tenants WHERE id = current_tenant_id()
                """,
                "REVOKE ALL ON tenant_self_view FROM PUBLIC",
                "GRANT SELECT ON tenant_self_view TO restoos_app",
            ],
            reverse_sql=[
                "DROP VIEW IF EXISTS tenant_self_view",
                "DROP FUNCTION IF EXISTS current_tenant_id()",
            ],
        ),
    ]
