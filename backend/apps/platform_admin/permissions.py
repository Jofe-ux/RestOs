"""Permisos de plataforma por rol (MATRIZ_ROLES_PERMISOS §8). Denegar por defecto."""
from __future__ import annotations

PERMISSIONS = frozenset(
    {
        "platform.tenant.view",
        "platform.tenant.create",
        "platform.tenant.manage",
        "platform.plan.view",
        "platform.plan.manage",
        "platform.subscription.view",
        "platform.subscription.manage",
        "platform.payment.register",
        "platform.payment.void",
        "platform.audit.view",
        "platform.identity.reset_mfa",
    }
)
VIEW = frozenset(p for p in PERMISSIONS if p.endswith(".view"))

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "superadmin": PERMISSIONS,
    "billing": frozenset({"platform.subscription.view", "platform.payment.register", "platform.payment.void"}),
    "support": frozenset({"platform.tenant.view"}),
    "auditor": VIEW,
}
