from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "apps.identity"
    label = "identity"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.tenancy.hooks import register_session_check

        from . import schema  # noqa: F401  (registra la extensión OpenAPI)
        from .security import check_identity_session

        register_session_check(check_identity_session)
