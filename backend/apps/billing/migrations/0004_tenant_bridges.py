"""Puentes del restaurante hacia facturación (MODELO_MULTI_TENANT §4.2; ISO-18 y 19).

``billing.report_payment`` y ``billing.request_grace_extension`` (dueño ``restoos_billing``) actúan SOLO sobre
el tenant del contexto: no reciben identificadores de restaurante ni de suscripción. El restaurante consulta
lo suyo mediante vistas filtradas.
"""
from django.db import migrations, models

FIXED = "SET search_path = pg_catalog, pg_temp"

PRIVILEGES = [
    "GRANT EXECUTE ON FUNCTION current_tenant_id() TO restoos_billing",
    "GRANT SELECT (id, tenant_id, status, current_period_end) ON subscriptions TO restoos_billing",
    "GRANT SELECT, INSERT ON payment_reports, grace_extensions TO restoos_billing",
    "CREATE SCHEMA billing AUTHORIZATION restoos_owner",
    "REVOKE ALL ON SCHEMA billing FROM PUBLIC",
    "GRANT USAGE ON SCHEMA billing TO restoos_app",
    "GRANT USAGE, CREATE ON SCHEMA billing TO restoos_billing",
]

# Devuelven NULL cuando no procede: sin suscripción vigente, repetido o demasiadas solicitudes pendientes.
REPORT = f"""
CREATE FUNCTION billing.report_payment(p_amount numeric, p_currency text, p_paid_on date, p_reference text)
RETURNS uuid LANGUAGE plpgsql VOLATILE SECURITY DEFINER {FIXED} AS $fn$
DECLARE
    v_tenant uuid := public.current_tenant_id();
    v_member uuid := nullif(current_setting('app.membership_id', true), '')::uuid;
    v_subscription uuid;
    v_id uuid := gen_random_uuid();
BEGIN
    IF v_tenant IS NULL OR v_member IS NULL OR p_amount <= 0 THEN RETURN NULL; END IF;
    PERFORM pg_advisory_xact_lock(hashtext('payment-report:' || v_tenant::text));
    SELECT s.id INTO v_subscription FROM public.subscriptions s
    WHERE s.tenant_id = v_tenant AND s.status <> 'cancelled';
    IF v_subscription IS NULL THEN RETURN NULL; END IF;
    IF EXISTS (SELECT 1 FROM public.payment_reports r WHERE r.subscription_id = v_subscription
               AND r.status = 'pending' AND r.reference = p_reference) THEN RETURN NULL; END IF;
    IF (SELECT count(*) FROM public.payment_reports r
        WHERE r.subscription_id = v_subscription AND r.status = 'pending') >= 5 THEN RETURN NULL; END IF;
    INSERT INTO public.payment_reports (id, created_at, updated_at, subscription_id, reported_by_membership_id, amount,
        currency, paid_on, reference, status, resolved_by, resolved_payment_id, resolution_note)
    VALUES (v_id, now(), now(), v_subscription, v_member, p_amount, p_currency, p_paid_on, p_reference, 'pending', '',
        NULL, '');
    RETURN v_id;
END $fn$
"""

EXTENSION = f"""
CREATE FUNCTION billing.request_grace_extension(p_reason text) RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER {FIXED} AS $fn$
DECLARE
    v_tenant uuid := public.current_tenant_id();
    v_member uuid := nullif(current_setting('app.membership_id', true), '')::uuid;
    v_subscription record;
    v_id uuid := gen_random_uuid();
BEGIN
    IF v_tenant IS NULL OR v_member IS NULL OR btrim(p_reason) = '' THEN RETURN NULL; END IF;
    PERFORM pg_advisory_xact_lock(hashtext('grace-request:' || v_tenant::text));
    SELECT s.id, s.status, s.current_period_end INTO v_subscription FROM public.subscriptions s
    WHERE s.tenant_id = v_tenant AND s.status <> 'cancelled';
    IF v_subscription.id IS NULL OR v_subscription.status = 'suspended' THEN RETURN NULL; END IF;
    IF EXISTS (SELECT 1 FROM public.grace_extensions g WHERE g.subscription_id = v_subscription.id
               AND g.status = 'pending') THEN RETURN NULL; END IF;
    INSERT INTO public.grace_extensions (id, created_at, updated_at, subscription_id, applies_to_period_end,
        requested_by, reason, status, approved_by, extra_days)
    VALUES (v_id, now(), now(), v_subscription.id, v_subscription.current_period_end, v_member::text,
        left(btrim(p_reason), 300), 'pending', '', 0);
    RETURN v_id;
END $fn$
"""

VIEWS = [
    """
    CREATE VIEW tenant_payment_reports_view WITH (security_barrier = true) AS
    SELECT r.id, r.created_at, r.amount, r.currency, r.paid_on, r.reference, r.status, r.resolution_note
    FROM payment_reports r JOIN subscriptions s ON s.id = r.subscription_id
    WHERE s.tenant_id = current_tenant_id()
    """,
    """
    CREATE VIEW tenant_grace_extensions_view WITH (security_barrier = true) AS
    SELECT g.id, g.created_at, g.reason, g.status, g.extra_days
    FROM grace_extensions g JOIN subscriptions s ON s.id = g.subscription_id
    WHERE s.tenant_id = current_tenant_id()
    """,
    "REVOKE ALL ON tenant_payment_reports_view, tenant_grace_extensions_view FROM PUBLIC",
    "GRANT SELECT ON tenant_payment_reports_view, tenant_grace_extensions_view TO restoos_app",
]


def _owned(signature: str) -> list[str]:
    return [
        f"ALTER FUNCTION {signature} OWNER TO restoos_billing",
        f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {signature} TO restoos_app",
    ]


class Migration(migrations.Migration):
    dependencies = [("billing", "0003_catalog_and_default_policy")]

    operations = [
        migrations.AddField(
            model_name="paymentreport",
            name="resolution_note",
            field=models.CharField(blank=True, db_default="", default="", max_length=300),
        ),
        migrations.RunSQL(PRIVILEGES),
        migrations.RunSQL([(REPORT, None), *_owned("billing.report_payment(numeric, text, date, text)")]),
        migrations.RunSQL([(EXTENSION, None), *_owned("billing.request_grace_extension(text)")]),
        migrations.RunSQL(VIEWS),
    ]
