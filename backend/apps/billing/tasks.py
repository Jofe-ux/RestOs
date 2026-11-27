from celery import shared_task

from . import services


@shared_task(name="billing.evaluate_subscriptions")
def evaluate_subscriptions() -> int:
    """Tarea horaria y convergente (RN-SUB-1)."""
    return services.evaluate_all()
