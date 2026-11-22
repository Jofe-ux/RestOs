"""Modelo base de las tablas de tenant.

Toda tabla de negocio declara explícitamente ``tenant_id`` (MODELO_DATOS §1 y §15), RLS forzada y
``UNIQUE (tenant_id, id)`` para permitir claves foráneas compuestas. El filtro del ORM es la
primera barrera; la política RLS de PostgreSQL es la segunda.
"""
from __future__ import annotations

import uuid

import uuid_utils
from django.db import models

from .context import TenantContextMissing, get_current_tenant_id


def new_uuid() -> uuid.UUID:
    """UUID v7 (ordenable en el tiempo, P-08) como ``uuid.UUID`` estándar."""
    return uuid.UUID(bytes=uuid_utils.uuid7().bytes)


class TenantQuerySet(models.QuerySet):
    pass


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    """Filtra por el tenant del contexto actual. Sin contexto, falla de forma explícita."""

    def get_queryset(self):
        tenant_id = get_current_tenant_id()
        if tenant_id is None:
            raise TenantContextMissing("Consulta de negocio sin contexto de tenant.")
        return super().get_queryset().filter(tenant_id=tenant_id)


class TenantModel(models.Model):
    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    tenant_id = models.UUIDField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantManager()
    # Solo para plataforma, migraciones y pruebas que demuestran que RLS protege aun sin filtro del ORM.
    unscoped = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        context_tenant = get_current_tenant_id()
        if self.tenant_id is None:
            if context_tenant is None:
                raise TenantContextMissing("No se puede guardar sin contexto de tenant.")
            self.tenant_id = context_tenant
        elif context_tenant is not None and self.tenant_id != context_tenant:
            raise PermissionError("El objeto pertenece a otro tenant.")
        super().save(*args, **kwargs)
