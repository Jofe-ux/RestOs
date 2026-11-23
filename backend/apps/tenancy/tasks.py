"""Tareas Celery con contexto de tenant (docs/MODELO_MULTI_TENANT.md §7).

Toda tarea de tenant recibe ``tenant_id`` como PRIMER argumento y se ejecuta dentro de
``tenant_context``. Una tarea sin tenant se rechaza: ejecutaría sin RLS efectiva.
Las tareas de plataforma usan solo tablas de plataforma y encolan subtareas de tenant.
"""
from __future__ import annotations

import functools

from celery import shared_task

from .context import TenantContextMissing, tenant_context


def tenant_task(func=None, **celery_options):
    def decorate(f):
        @shared_task(name=f"{f.__module__}.{f.__qualname__}", **celery_options)
        @functools.wraps(f)
        def wrapper(tenant_id, *args, membership_id=None, **kwargs):
            if not tenant_id:
                raise TenantContextMissing("Una tarea de tenant exige tenant_id.")
            with tenant_context(tenant_id, membership_id):
                return f(*args, **kwargs)

        return wrapper

    return decorate(func) if func else decorate
