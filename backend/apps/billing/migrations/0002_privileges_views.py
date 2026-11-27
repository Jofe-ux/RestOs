"""Privilegios, integridad y vistas puente de las tablas de plataforma de facturación.

* ``restoos_platform`` gestiona las tablas; el rol de aplicación NO tiene privilegios sobre ellas.
* El tenant ve únicamente su propio estado mediante vistas ``security_barrier`` filtradas por
  ``current_tenant_id()`` (MODELO_MULTI_TENANT §4.2). Sin contexto no devuelven filas.
* ``platform_audit_log`` es de solo inserción; ``subscription_payments`` no se borra y solo se puede anular.
"""
from django.db import migrations

TABLES = [
    "modules", "plans", "plan_prices", "plan_modules", "plan_limits", "tenant_modules", "tenant_limit_overrides",
    "billing_policies", "subscriptions", "subscription_payments", "payment_reports", "grace_extensions",
    "platform_audit_log",
]

PRIVILEGES = [f"REVOKE ALL ON {t} FROM PUBLIC" for t in TABLES] + [
    "GRANT SELECT ON modules TO restoos_platform",
    "GRANT SELECT, INSERT, UPDATE ON plans, plan_modules, plan_limits, billing_policies, tenant_modules, "
    "tenant_limit_overrides, subscriptions, payment_reports, grace_extensions TO restoos_platform",
    "GRANT DELETE ON plan_modules, plan_limits, tenant_limit_overrides TO restoos_platform",
    "GRANT SELECT, INSERT ON plan_prices TO restoos_platform",
    "GRANT SELECT, INSERT ON subscription_payments TO restoos_platform",
    "GRANT UPDATE (voided_at, void_reason, voided_by, updated_at) ON subscription_payments TO restoos_platform",
    "GRANT SELECT, INSERT ON platform_audit_log TO restoos_platform",
]

FOREIGN_KEYS = [
    f"ALTER TABLE {t} ADD CONSTRAINT {t}_tenant_fk FOREIGN KEY (tenant_id) REFERENCES tenants (id)"
    for t in ("tenant_modules", "tenant_limit_overrides", "subscriptions")
]

INTEGRITY = [
    'CREATE TRIGGER "platform_audit_log_append_only" BEFORE UPDATE OR DELETE ON platform_audit_log '
    "FOR EACH ROW EXECUTE FUNCTION forbid_mutation()",
    'CREATE TRIGGER "subscription_payments_no_delete" BEFORE DELETE ON subscription_payments '
    "FOR EACH ROW EXECUTE FUNCTION forbid_mutation()",
    """
    CREATE FUNCTION subscription_payments_only_void() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF OLD.voided_at IS NOT NULL THEN
        RAISE EXCEPTION 'un pago anulado no se modifica' USING ERRCODE = 'check_violation';
      END IF;
      IF NEW.voided_at IS NULL OR btrim(NEW.void_reason) = ''
         OR (to_jsonb(NEW) - '{voided_at,void_reason,voided_by,updated_at}'::text[])
            IS DISTINCT FROM (to_jsonb(OLD) - '{voided_at,void_reason,voided_by,updated_at}'::text[]) THEN
        RAISE EXCEPTION 'un pago solo puede anularse, con motivo' USING ERRCODE = 'check_violation';
      END IF;
      RETURN NEW;
    END $$
    """,
    "CREATE TRIGGER subscription_payments_only_void BEFORE UPDATE ON subscription_payments "
    "FOR EACH ROW EXECUTE FUNCTION subscription_payments_only_void()",
]

VIEWS = [
    """
    CREATE VIEW tenant_subscription_view WITH (security_barrier = true) AS
    SELECT s.tenant_id, s.status, s.billing_cycle, s.current_period_end, s.grace_until, s.trial_ends_on,
           p.name AS plan_name, bp.notice_days, bp.allow_close_cash, bp.allow_resolve_orders, bp.allow_export,
           coalesce((
             SELECT jsonb_object_agg(l.key, l.value) FROM (
               SELECT pl.key, pl.value FROM plan_limits pl
               WHERE pl.plan_id = s.plan_id
                 AND NOT EXISTS (SELECT 1 FROM tenant_limit_overrides o WHERE o.tenant_id = s.tenant_id AND o.key = pl.key)
               UNION ALL
               SELECT o.key, o.value FROM tenant_limit_overrides o WHERE o.tenant_id = s.tenant_id
             ) l
           ), '{}'::jsonb) AS limits
    FROM subscriptions s
    JOIN plans p ON p.id = s.plan_id
    JOIN billing_policies bp ON bp.id = s.billing_policy_id
    WHERE s.tenant_id = current_tenant_id()
    ORDER BY (s.status = 'cancelled'), s.created_at DESC
    LIMIT 1
    """,
    """
    CREATE VIEW tenant_modules_view WITH (security_barrier = true) AS
    SELECT code AS module_code FROM modules WHERE is_core AND current_tenant_id() IS NOT NULL
    UNION
    SELECT module_code FROM tenant_modules WHERE tenant_id = current_tenant_id() AND enabled
    """,
    "REVOKE ALL ON tenant_subscription_view, tenant_modules_view FROM PUBLIC",
    "GRANT SELECT ON tenant_subscription_view, tenant_modules_view TO restoos_app",
]


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial"), ("tenancy", "0002_integrity")]

    operations = [
        migrations.RunSQL(PRIVILEGES),
        migrations.RunSQL(FOREIGN_KEYS),
        migrations.RunSQL(INTEGRITY),
        migrations.RunSQL(VIEWS),
    ]
