from celery import shared_task

from . import publisher


@shared_task(name="realtime.publish")
def publish() -> int:
    """Difunde los eventos confirmados que aún no se publicaron (cada pocos segundos)."""
    return publisher.publish_all()
