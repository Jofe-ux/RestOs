"""Privilegios y funciones puente del aprovisionamiento (MODELO_MULTI_TENANT §4.3 y §4.3.1).

``provisioning.seed_tenant`` (dueño ``restoos_provisioner``, ejecutable solo por ``restoos_platform``) siembra
un restaurante en estado ``provisioning``. Los privilegios de su dueño son EXACTAMENTE ``PROVISIONER_GRANTS``
(ISO-23 compara los reales contra esta lista).

``auth.accept_invitation`` (dueño ``restoos_invitations``, ejecutable por ``restoos_app``) canjea una
invitación de un solo uso y vincula la identidad con la membresía invitada, bajo RLS.
"""
from django.db import migrations

FIXED = "SET search_path = pg_catalog, pg_temp"

# tabla -> privilegios del dueño de seed_tenant. ``branches`` se añade a la lista del documento (D-21).
PROVISIONER_GRANTS = {
    "roles": ("INSERT",),
    "tenant_settings": ("INSERT",),
    "payment_methods": ("INSERT",),
    "memberships": ("INSERT",),
    "employee_profiles": ("INSERT",),
    "branches": ("INSERT",),
    "membership_branch_roles": ("INSERT",),
    "tenant_event_counters": ("INSERT",),
    "tenant_seed_log": ("INSERT", "SELECT"),
    "tenants": ("SELECT",),
    "platform_audit_log": ("INSERT",),
}

PRIVILEGES = [
    "REVOKE ALL ON provisioning_jobs, tenant_seed_log, auth_tokens FROM PUBLIC",
    "GRANT SELECT, INSERT, UPDATE ON provisioning_jobs, auth_tokens TO restoos_platform",
    "GRANT SELECT ON tenant_seed_log TO restoos_platform",
    "ALTER TABLE provisioning_jobs ADD CONSTRAINT provisioning_jobs_tenant_fk FOREIGN KEY (tenant_id) REFERENCES tenants (id)",
    "ALTER TABLE tenant_seed_log ADD CONSTRAINT tenant_seed_log_tenant_fk FOREIGN KEY (tenant_id) REFERENCES tenants (id)",
    "ALTER TABLE auth_tokens ADD CONSTRAINT auth_tokens_tenant_fk FOREIGN KEY (tenant_id) REFERENCES tenants (id)",
    'CREATE TRIGGER "tenant_seed_log_append_only" BEFORE UPDATE OR DELETE ON tenant_seed_log '
    "FOR EACH ROW EXECUTE FUNCTION forbid_mutation()",
    *[f"GRANT {', '.join(p)} ON {t} TO restoos_provisioner" for t, p in PROVISIONER_GRANTS.items()],
    "GRANT EXECUTE ON FUNCTION current_tenant_id() TO restoos_invitations",
    "CREATE SCHEMA provisioning AUTHORIZATION restoos_owner",
    "REVOKE ALL ON SCHEMA provisioning FROM PUBLIC",
    "GRANT USAGE ON SCHEMA provisioning TO restoos_platform",
    "GRANT USAGE, CREATE ON SCHEMA provisioning TO restoos_provisioner",
    # canje de invitaciones: lo mínimo para validar el token, crear la identidad y activar la membresía
    "GRANT SELECT ON auth_tokens TO restoos_invitations",
    "GRANT UPDATE (used_at, identity_id, updated_at) ON auth_tokens TO restoos_invitations",
    "GRANT SELECT (id, status) ON tenants TO restoos_invitations",
    "GRANT SELECT (id, email, status), INSERT ON identities TO restoos_invitations",
    "GRANT SELECT (id, tenant_id, status, invited_email, identity_id) ON memberships TO restoos_invitations",
    "GRANT UPDATE (identity_id, status, accepted_at, updated_at) ON memberships TO restoos_invitations",
    "GRANT USAGE, CREATE ON SCHEMA auth TO restoos_invitations",
]

SEED = f"""
CREATE FUNCTION provisioning.seed_tenant(
    p_tenant_id uuid, p_seed_version integer, p_membership_id uuid, p_admin_name text, p_admin_email text,
    p_branch_id uuid, p_branch_code text, p_branch_name text
) RETURNS boolean LANGUAGE plpgsql VOLATILE SECURITY DEFINER {FIXED} AS $fn$
DECLARE
    v_previous text := current_setting('app.tenant_id', true);
    v_status text;
    v_fail text := current_setting('provisioning.fail_after', true);  -- inyección de fallos de las pruebas
    v_owner_role uuid := gen_random_uuid();
    v_now timestamptz := now();
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext(p_tenant_id::text));
    IF p_seed_version <> 1 THEN
        RAISE EXCEPTION 'versión de semilla desconocida: %', p_seed_version USING ERRCODE = 'invalid_parameter_value';
    END IF;
    IF EXISTS (SELECT 1 FROM public.tenant_seed_log l WHERE l.tenant_id = p_tenant_id AND l.seed_version = p_seed_version) THEN
        RETURN false;
    END IF;
    SELECT t.status INTO v_status FROM public.tenants t WHERE t.id = p_tenant_id;
    IF v_status IS DISTINCT FROM 'provisioning' THEN
        RAISE EXCEPTION 'el restaurante no existe o no está en aprovisionamiento' USING ERRCODE = 'invalid_parameter_value';
    END IF;
    PERFORM set_config('app.tenant_id', p_tenant_id::text, true);

    INSERT INTO public.tenant_event_counters (id, tenant_id, created_at, updated_at, stream_key, last_seq)
    VALUES (gen_random_uuid(), p_tenant_id, v_now, v_now, 't', 0) ON CONFLICT DO NOTHING;
    IF v_fail = 'counters' THEN RAISE EXCEPTION 'fallo inyectado: counters'; END IF;

    INSERT INTO public.tenant_settings (id, tenant_id, created_at, updated_at, key, value)
    SELECT gen_random_uuid(), p_tenant_id, v_now, v_now, s.key, s.value::jsonb
    FROM (VALUES ('pin_length', '4'), ('offline_queue_ttl_hours', '12'), ('offline_snapshot_ttl_hours', '12'),
                 ('approval_expiry_minutes', '10'), ('self_authorization_limit', '0')) AS s(key, value)
    ON CONFLICT DO NOTHING;
    IF v_fail = 'settings' THEN RAISE EXCEPTION 'fallo inyectado: settings'; END IF;

    INSERT INTO public.payment_methods (id, tenant_id, created_at, updated_at, code, name, is_active, requires_reference)
    SELECT gen_random_uuid(), p_tenant_id, v_now, v_now, m.code, m.name, true, m.ref
    FROM (VALUES ('cash', 'Efectivo', false), ('card', 'Tarjeta (registro manual)', true), ('qr', 'QR (registro manual)', true),
                 ('transfer', 'Transferencia', true), ('other', 'Otro', false)) AS m(code, name, ref)
    ON CONFLICT DO NOTHING;
    IF v_fail = 'payment_methods' THEN RAISE EXCEPTION 'fallo inyectado: payment_methods'; END IF;

    INSERT INTO public.roles (id, tenant_id, created_at, updated_at, name, base_code, is_system, is_locked)
    SELECT CASE WHEN r.code = 'PRO' THEN v_owner_role ELSE gen_random_uuid() END,
           p_tenant_id, v_now, v_now, r.name, r.code, true, r.code = 'PRO'
    FROM (VALUES ('PRO', 'Propietario'), ('ADM', 'Administrador'), ('GER', 'Gerente / Supervisor'),
                 ('ENC', 'Encargado de sucursal'), ('MES', 'Mesero'), ('COC', 'Cocina'), ('CAJ', 'Cajero'),
                 ('REC', 'Recepcionista'), ('INV', 'Encargado de inventario'), ('COM', 'Encargado de compras'),
                 ('DEL', 'Encargado de delivery'), ('CON', 'Contador'), ('AUD', 'Auditor')) AS r(code, name)
    ON CONFLICT DO NOTHING;
    IF v_fail = 'roles' THEN RAISE EXCEPTION 'fallo inyectado: roles'; END IF;

    INSERT INTO public.branches (id, tenant_id, created_at, updated_at, name, code, is_active)
    VALUES (p_branch_id, p_tenant_id, v_now, v_now, p_branch_name, p_branch_code, true);
    IF v_fail = 'branches' THEN RAISE EXCEPTION 'fallo inyectado: branches'; END IF;

    INSERT INTO public.memberships (id, tenant_id, created_at, updated_at, display_name, status, invited_email, invited_at)
    VALUES (p_membership_id, p_tenant_id, v_now, v_now, p_admin_name, 'invited', lower(p_admin_email), v_now);
    IF v_fail = 'memberships' THEN RAISE EXCEPTION 'fallo inyectado: memberships'; END IF;

    INSERT INTO public.employee_profiles (id, tenant_id, created_at, updated_at, membership_id, full_name, phone, national_id, notes)
    VALUES (gen_random_uuid(), p_tenant_id, v_now, v_now, p_membership_id, p_admin_name, '', '', '');
    IF v_fail = 'employee_profiles' THEN RAISE EXCEPTION 'fallo inyectado: employee_profiles'; END IF;

    INSERT INTO public.membership_branch_roles (id, tenant_id, created_at, updated_at, membership_id, branch_id, role_id)
    VALUES (gen_random_uuid(), p_tenant_id, v_now, v_now, p_membership_id, p_branch_id, v_owner_role);
    IF v_fail = 'membership_branch_roles' THEN RAISE EXCEPTION 'fallo inyectado: membership_branch_roles'; END IF;

    INSERT INTO public.tenant_seed_log (id, tenant_id, seed_version, applied_at)
    VALUES (gen_random_uuid(), p_tenant_id, p_seed_version, v_now);
    INSERT INTO public.platform_audit_log (id, created_at, actor, action, entity_type, entity_id, tenant_id, details, reason)
    VALUES (gen_random_uuid(), v_now, 'provisioning', 'tenant.seed', 'Tenant', p_tenant_id::text, p_tenant_id,
            jsonb_build_object('seed_version', p_seed_version), '');
    IF v_fail = 'audit' THEN RAISE EXCEPTION 'fallo inyectado: audit'; END IF;

    PERFORM set_config('app.tenant_id', coalesce(v_previous, ''), true);
    RETURN true;
END $fn$
"""

ACCEPT = f"""
CREATE FUNCTION auth.accept_invitation(p_token_hash text, p_password_hash text) RETURNS boolean
LANGUAGE plpgsql VOLATILE SECURITY DEFINER {FIXED} AS $fn$
DECLARE
    v_previous text := current_setting('app.tenant_id', true);
    v_token record;
    v_email text;
    v_identity uuid;
    v_identity_status text;
    v_ok boolean := false;
BEGIN
    SELECT a.id, a.tenant_id, a.membership_id INTO v_token FROM public.auth_tokens a
    WHERE a.token_hash = p_token_hash AND a.kind = 'invite' AND a.used_at IS NULL AND a.expires_at > now()
    FOR UPDATE;
    IF NOT FOUND THEN RETURN false; END IF;
    IF NOT EXISTS (SELECT 1 FROM public.tenants t WHERE t.id = v_token.tenant_id AND t.status = 'active') THEN
        RETURN false;
    END IF;
    PERFORM set_config('app.tenant_id', v_token.tenant_id::text, true);
    SELECT m.invited_email INTO v_email FROM public.memberships m
    WHERE m.id = v_token.membership_id AND m.status = 'invited' AND m.identity_id IS NULL;
    IF v_email IS NOT NULL THEN
        -- Dos invitaciones simultáneas al mismo correo no crean dos identidades.
        PERFORM pg_advisory_xact_lock(hashtext(lower(v_email)));
        SELECT i.id, i.status INTO v_identity, v_identity_status FROM public.identities i
        WHERE lower(i.email::text) = lower(v_email);
        IF v_identity IS NULL THEN
            v_identity := gen_random_uuid();
            INSERT INTO public.identities (id, email, password_hash, mfa_secret_enc, mfa_enabled, email_verified_at, status,
                                           password_changed_at, failed_login_count, created_at, updated_at)
            VALUES (v_identity, lower(v_email), p_password_hash, '', false, now(), 'active', now(), 0, now(), now());
            v_identity_status := 'active';
        END IF;
        -- Una identidad existente se VINCULA: su contraseña no se toca (FLUJOS F1, paso 4).
        IF v_identity_status = 'active' THEN
            UPDATE public.memberships SET identity_id = v_identity, status = 'active', accepted_at = now(), updated_at = now()
            WHERE id = v_token.membership_id;
            UPDATE public.auth_tokens SET used_at = now(), identity_id = v_identity, updated_at = now() WHERE id = v_token.id;
            v_ok := true;
        END IF;
    END IF;
    PERFORM set_config('app.tenant_id', coalesce(v_previous, ''), true);
    RETURN v_ok;
END $fn$
"""

SEED_SIGNATURE = "provisioning.seed_tenant(uuid, integer, uuid, text, text, uuid, text, text)"
ACCEPT_SIGNATURE = "auth.accept_invitation(text, text)"


def _owned(signature: str, owner: str, executor: str) -> list[str]:
    return [
        f"ALTER FUNCTION {signature} OWNER TO {owner}",
        f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {signature} TO {executor}",
    ]


class Migration(migrations.Migration):
    dependencies = [
        ("provisioning", "0001_initial"),
        ("billing", "0003_catalog_and_default_policy"),
        ("core", "0003_provisioning_tables"),
        ("realtime", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(PRIVILEGES),
        # params=None: el cuerpo contiene «%» que no deben interpretarse como marcadores.
        migrations.RunSQL([(SEED, None), *_owned(SEED_SIGNATURE, "restoos_provisioner", "restoos_platform")]),
        migrations.RunSQL([(ACCEPT, None), *_owned(ACCEPT_SIGNATURE, "restoos_invitations", "restoos_app")]),
    ]
