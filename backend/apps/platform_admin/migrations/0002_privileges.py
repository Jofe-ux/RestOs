from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("platform_admin", "0001_initial")]

    operations = [
        migrations.RunSQL(
            [
                "REVOKE ALL ON platform_users FROM PUBLIC",
                "GRANT SELECT, INSERT, UPDATE ON platform_users TO restoos_platform",
            ]
        )
    ]
