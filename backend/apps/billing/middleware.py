"""Aplica el estado de la suscripción y los módulos a cada vista de tenant (RN-SUB-6, RN-MOD-2, P-29).

Va DESPUÉS de ``TenantContextMiddleware``: ``process_view`` se ejecuta dentro de su transacción.

Cada vista declara:

* ``op_classes = {"<acción o método>": "read|export|settle|admin|create"}``. Los métodos seguros son ``read``
  por defecto; un método de escritura sin declarar se trata como ``create`` (falla cerrado) y una prueba
  falla si falta la declaración (SEG-16).
* ``required_module = "<código>"`` si pertenece a un módulo activable.
* ``subscription_exempt = True`` solo para autenticación y salud (no son operaciones del negocio).
"""
from __future__ import annotations

from django.http import JsonResponse

from . import hooks
from .access import current_state, enabled_modules
from .states import decide

SAFE_METHODS = ("get", "head", "options")

MESSAGES = {
    "subscription_restricted": (402, "La suscripción no permite esta operación."),
    "account_suspended": (403, "La cuenta del restaurante está suspendida."),
    "subscription_cancelled": (403, "La suscripción está cancelada."),
    "module_not_enabled": (403, "El módulo no está habilitado para este restaurante."),
}


def action_for(view_func, method: str) -> str:
    """Nombre de la acción (ViewSet) o método HTTP."""
    return (getattr(view_func, "actions", None) or {}).get(method, method)


def op_class_for(view_cls, view_func, method: str) -> str:
    declared = getattr(view_cls, "op_classes", {})
    action = action_for(view_func, method)
    if action in declared:
        return declared[action]
    return "read" if method in SAFE_METHODS else "create"


def _reject(code: str) -> JsonResponse:
    status, message = MESSAGES[code]
    return JsonResponse({"code": code, "message": message}, status=status)


class SubscriptionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        ctx = getattr(request, "tenant_ctx", None)
        if ctx is None:
            return None  # sin sesión de tenant: la autorización de la vista la rechaza
        view_cls = getattr(view_func, "cls", None) or getattr(view_func, "view_class", None)
        if getattr(view_cls, "subscription_exempt", False):
            return None
        module = getattr(view_cls, "required_module", None)
        if module and module not in enabled_modules():
            return _reject("module_not_enabled")
        method = request.method.lower()
        if method == "options":
            return None
        state = current_state()
        op_class = op_class_for(view_cls, view_func, "get" if method == "head" else method)
        privileged = pendings = False
        if state.status in ("suspended", "cancelled"):
            privileged = hooks.is_privileged(ctx.membership_id)
            pendings = hooks.has_pendings(ctx.membership_id)
        code = decide(state.status, op_class, state.policy, privileged=privileged, has_pendings=pendings)
        return _reject(code) if code else None
