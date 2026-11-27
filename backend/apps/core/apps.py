from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.tenancy.hooks import register_session_check

        from . import usage  # noqa: F401  (registra el uso de los limites del plan)
        from .pins import check_terminal_session

        register_session_check(check_terminal_session)  # sesiones abiertas con PIN

        from apps.billing import hooks as billing_hooks

        from .notifications import notify_subscription

        billing_hooks.register_notifier(notify_subscription)
