"""Configuración mínima de Celery (fase 0). Las tareas con contexto de tenant llegan en la fase 1."""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("restoos")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
