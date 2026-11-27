"""Alta de un restaurante (FLUJOS_OPERATIVOS F1, P-21).

Todo el alta es UNA transacción del alias ``platform``: tablas de plataforma más la función
``provisioning.seed_tenant``, que siembra las tablas del tenant. Los efectos externos (correo) van DESPUÉS
del COMMIT, con un trabajo reanudable.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
import uuid
from dataclasses import asdict, dataclass, field

from django.conf import settings
from django.core.mail import send_mail
from django.core.validators import validate_email, validate_slug
from django.db import IntegrityError, connections, transaction
from django.utils import timezone

from apps.billing import services as billing
from apps.billing.models import LimitKey, Plan, PlatformAuditLog, TenantLimitOverride
from apps.tenancy import services as tenancy
from apps.tenancy.base import new_uuid

from .models import AuthToken, ProvisioningJob

DB = "platform"
SEED_VERSION = 1
INVITE_TTL = dt.timedelta(days=7)
MAX_ATTEMPTS = 8
SWEEP_AFTER = dt.timedelta(minutes=5)


class ProvisioningError(Exception):
    code = "provisioning_error"


class SlugTaken(ProvisioningError):
    code = "slug_taken"


class IdempotencyMismatch(ProvisioningError):
    code = "idempotency_mismatch"


@dataclass(frozen=True)
class Request:
    slug: str
    trade_name: str
    plan_id: uuid.UUID
    admin_name: str
    admin_email: str
    branch_name: str = "Principal"
    branch_code: str = "CEN"
    legal_name: str = ""
    currency: str = "BOB"
    timezone: str = "America/La_Paz"
    billing_cycle: str = "monthly"
    trial: bool = True
    limits: dict = field(default_factory=dict)  # sobrescrituras del plan: {clave: entero o None}

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, default=str).encode()).hexdigest()


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _validate(request: Request) -> None:
    validate_slug(request.slug)
    validate_email(request.admin_email)
    for name in ("trade_name", "admin_name", "branch_name", "branch_code"):
        if not getattr(request, name).strip():
            raise ProvisioningError(f"El campo «{name}» es obligatorio.")
    unknown = set(request.limits) - set(LimitKey.values)
    if unknown:
        raise ProvisioningError(f"Límites desconocidos: {sorted(unknown)}")


def _existing(key: str, digest: str) -> ProvisioningJob | None:
    job = ProvisioningJob.objects.filter(idempotency_key=key).first()
    if job and job.payload_hash != digest:
        raise IdempotencyMismatch("La clave de idempotencia ya se usó con otros datos.")
    return job


def provision(request: Request, *, idempotency_key: str, actor: str) -> tuple[ProvisioningJob, bool]:
    """Devuelve ``(job, creado)``. Repetir con la misma clave devuelve el trabajo existente (AC-F1b)."""
    if not idempotency_key.strip():
        raise ProvisioningError("Se requiere una clave de idempotencia.")
    digest = request.digest()
    if job := _existing(idempotency_key, digest):
        return job, False
    _validate(request)
    plan = Plan.objects.get(pk=request.plan_id, is_active=True)
    try:
        with transaction.atomic(using=DB):
            tenant_id = tenancy.create_tenant(
                slug=request.slug, trade_name=request.trade_name, legal_name=request.legal_name,
                currency=request.currency, timezone=request.timezone,
            )
            # La clave única se reserva al principio: una solicitud simultánea espera aquí.
            job = ProvisioningJob.objects.create(
                idempotency_key=idempotency_key, payload_hash=digest, tenant_id=tenant_id,
                seed_version=SEED_VERSION, requested_by=actor,
            )
            for key, value in request.limits.items():
                TenantLimitOverride.objects.create(tenant_id=tenant_id, key=key, value=value)
            billing.create_subscription(
                tenant_id, plan, actor=actor, billing_cycle=request.billing_cycle,
                currency=request.currency, trial=request.trial,
            )
            membership_id = new_uuid()
            with connections[DB].cursor() as cursor:
                cursor.execute(
                    "select provisioning.seed_tenant(%s, %s, %s, %s, %s, %s, %s, %s)",
                    [tenant_id, SEED_VERSION, membership_id, request.admin_name.strip(), request.admin_email.strip(),
                     new_uuid(), request.branch_code.strip(), request.branch_name.strip()],
                )
            # El hash es provisional e inservible: el token real se genera al enviar el correo.
            AuthToken.objects.create(
                kind=AuthToken.Kind.INVITE, tenant_id=tenant_id, membership_id=membership_id,
                email=request.admin_email.strip().lower(),
                token_hash=token_hash(secrets.token_urlsafe(32)), expires_at=timezone.now() + INVITE_TTL,
            )
            tenancy.activate_tenant(tenant_id)
            job.status = ProvisioningJob.Status.DB_COMMITTED
            job.save(using=DB)
            PlatformAuditLog.objects.create(
                actor=actor, action="tenant.provision", entity_type="ProvisioningJob", entity_id=str(job.pk),
                tenant_id=tenant_id, details={"plan": plan.name, "slug": request.slug},
            )
    except IntegrityError as exc:
        if job := _existing(idempotency_key, digest):  # otra ejecución con la misma clave ganó la carrera
            return job, False
        if "slug" in str(exc):
            raise SlugTaken(f"El identificador «{request.slug}» ya está en uso.") from exc
        raise
    return job, True


def _send_invitation(job: ProvisioningJob) -> None:
    """Genera un token nuevo, guarda solo su hash y envía el enlace al correo invitado."""
    token = AuthToken.objects.select_for_update().get(
        tenant_id=job.tenant_id, kind=AuthToken.Kind.INVITE, used_at__isnull=True
    )
    raw = secrets.token_urlsafe(32)
    token.token_hash, token.expires_at = token_hash(raw), timezone.now() + INVITE_TTL
    token.save(using=DB)
    # El token va en el fragmento (#): no llega a los registros del servidor web.
    link = f"{settings.FRONTEND_URL}/invitacion#token={raw}"
    send_mail(
        "Tu acceso a RestoOS",
        f"Se creó tu restaurante en RestoOS. Define tu contraseña con este enlace (vence en 7 días):\n\n{link}\n",
        settings.DEFAULT_FROM_EMAIL,
        [token.email],
    )


def finish_provisioning(job_id: uuid.UUID) -> str:
    """Pasos posteriores al COMMIT. Seguro de repetir: un trabajo completado no reenvía nada (AC-F1c).

    Si el proceso muere entre el envío y el COMMIT del estado, el reintento genera un enlace nuevo (el
    anterior deja de valer): la entrega es «al menos una vez».
    """
    with transaction.atomic(using=DB):
        job = ProvisioningJob.objects.select_for_update().get(pk=job_id)
        if job.status != ProvisioningJob.Status.DB_COMMITTED:
            return job.status
        job.attempts += 1
        try:
            with transaction.atomic(using=DB):
                _send_invitation(job)
        except Exception as exc:  # noqa: BLE001  el restaurante ya existe: se reintenta, no se revierte
            job.last_error = f"{type(exc).__name__}: {exc}"[:500]
            if job.attempts >= MAX_ATTEMPTS:
                job.status = ProvisioningJob.Status.FAILED
        else:
            job.status, job.last_error = ProvisioningJob.Status.COMPLETED, ""
        job.save(using=DB)
        return job.status


def sweep_pending(older_than: dt.timedelta = SWEEP_AFTER) -> int:
    """Retoma los trabajos confirmados que nadie terminó (caída antes de encolar, correo caído)."""
    limit = timezone.now() - older_than
    ids = list(
        ProvisioningJob.objects.filter(status=ProvisioningJob.Status.DB_COMMITTED, updated_at__lte=limit)
        .values_list("id", flat=True)
    )
    return sum(finish_provisioning(i) == ProvisioningJob.Status.COMPLETED for i in ids)


def accept_invitation(raw_token: str, password_hash: str) -> bool:
    """Canjea la invitación (alias ``default``, rol de aplicación, función ``auth.accept_invitation``)."""
    with transaction.atomic(using="default"), connections["default"].cursor() as cursor:
        cursor.execute("select auth.accept_invitation(%s, %s)", [token_hash(raw_token), password_hash])
        return cursor.fetchone()[0]


def resend_invitation(tenant_id: uuid.UUID, *, actor: str) -> str:
    """Genera y envía un enlace nuevo (el anterior deja de valer) si la invitación sigue sin usarse."""
    with transaction.atomic(using=DB):
        job = ProvisioningJob.objects.select_for_update().get(tenant_id=tenant_id)
        if not AuthToken.objects.filter(tenant_id=tenant_id, kind=AuthToken.Kind.INVITE, used_at__isnull=True).exists():
            raise ProvisioningError("La invitación ya fue aceptada.")
        job.status, job.attempts, job.last_error = ProvisioningJob.Status.DB_COMMITTED, 0, ""
        job.save(using=DB)
        PlatformAuditLog.objects.create(
            actor=actor, action="tenant.invitation_resend", entity_type="ProvisioningJob", entity_id=str(job.pk),
            tenant_id=tenant_id,
        )
    return finish_provisioning(job.pk)


def job_status(tenant_id: uuid.UUID) -> str | None:
    return ProvisioningJob.objects.filter(tenant_id=tenant_id).values_list("status", flat=True).first()
