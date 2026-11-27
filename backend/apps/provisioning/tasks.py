from celery import shared_task

from . import services


@shared_task(name="provisioning.sweep")
def sweep() -> int:
    """Cada 5 minutos: completa los trabajos confirmados que quedaron a medias."""
    return services.sweep_pending()
