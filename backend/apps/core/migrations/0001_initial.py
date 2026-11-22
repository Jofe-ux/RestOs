import django.db.models.deletion
from django.db import migrations, models

import apps.tenancy.base
from apps.tenancy.rls import tenant_table

_base_fields = [
    ("id", models.UUIDField(default=apps.tenancy.base.new_uuid, editable=False, primary_key=True, serialize=False)),
    ("tenant_id", models.UUIDField(editable=False)),
    ("created_at", models.DateTimeField(auto_now_add=True)),
    ("updated_at", models.DateTimeField(auto_now=True)),
]


class Migration(migrations.Migration):
    initial = True
    dependencies = [("tenancy", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="Branch",
            fields=_base_fields
            + [
                ("name", models.CharField(max_length=120)),
                ("code", models.CharField(max_length=24)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"db_table": "branches"},
        ),
        migrations.AddConstraint(
            model_name="branch",
            constraint=models.UniqueConstraint(fields=("tenant_id", "code"), name="branches_tenant_code_uniq"),
        ),
        migrations.RunSQL(**tenant_table("branches")),
        migrations.CreateModel(
            name="Membership",
            fields=_base_fields
            + [
                ("display_name", models.CharField(max_length=160)),
                (
                    "status",
                    models.CharField(
                        choices=[("invited", "Invited"), ("active", "Active"), ("suspended", "Suspended"), ("ended", "Ended")],
                        default="active",
                        max_length=16,
                    ),
                ),
            ],
            options={"db_table": "memberships"},
        ),
        migrations.RunSQL(**tenant_table("memberships")),
        migrations.CreateModel(
            name="BranchSetting",
            fields=_base_fields
            + [
                ("key", models.CharField(max_length=64)),
                ("value", models.JSONField(default=dict)),
                (
                    "branch",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="settings",
                        to="core.branch",
                    ),
                ),
            ],
            options={"db_table": "branch_settings"},
        ),
        migrations.AddConstraint(
            model_name="branchsetting",
            constraint=models.UniqueConstraint(fields=("branch", "key"), name="branch_settings_branch_key_uniq"),
        ),
        # Clave foránea COMPUESTA: una configuración no puede apuntar a una sucursal de otro tenant.
        migrations.RunSQL(
            **tenant_table(
                "branch_settings",
                composite_fks=(("branch_id", "branches", "branch_settings_tenant_branch_fk"),),
            )
        ),
    ]
