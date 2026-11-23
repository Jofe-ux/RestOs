from django.apps import AppConfig


class RealtimeConfig(AppConfig):
    name = "apps.realtime"
    label = "realtime"
    default_auto_field = "django.db.models.BigAutoField"
    def ready(self):
        from . import services  # noqa: F401  (registra los ganchos del outbox)
