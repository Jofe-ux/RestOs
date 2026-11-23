from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("tenancy", "0001_initial")]

    operations = [
        migrations.RunSQL(
            sql=[
                """
                CREATE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                  RAISE EXCEPTION 'la tabla % es de solo inserción (no admite %)', TG_TABLE_NAME, TG_OP
                    USING ERRCODE = 'restrict_violation';
                END $$
                """,
            ],
            reverse_sql=["DROP FUNCTION IF EXISTS forbid_mutation()"],
        )
    ]
