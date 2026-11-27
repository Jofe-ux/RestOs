"""El rol de aplicación puede registrar a quién se invita (``identity_id`` sigue sin poder escribirse)."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0006_terminals_and_pins")]

    operations = [
        migrations.RunSQL(
            [
                "GRANT INSERT (invited_email, invited_at) ON memberships TO restoos_app",
                "GRANT UPDATE (invited_at) ON memberships TO restoos_app",
            ]
        )
    ]
