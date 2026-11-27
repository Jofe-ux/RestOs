"""Puntos de extensión que implementan otros módulos (billing no importa módulos de producto).

* ``usage``: uso actual de un límite del plan (para validar cambios de plan, RN-SUB-13).
* ``open_operations``: ¿tiene el tenant cajas o sesiones de mesa abiertas? (corte controlado, RN-SUB-5).
* ``privileged`` y ``pendings``: propietario/administrador y pendientes propios (RN-SUB-11). Hasta que existan
  roles, cajas y órdenes, ambos responden ``False``: en ``suspended`` todo se deniega (falla cerrado).
"""
from __future__ import annotations

import uuid
from collections.abc import Callable

_usage: dict[str, Callable[[uuid.UUID], int]] = {}
_open_operations: list[Callable[[uuid.UUID], bool]] = []
_privileged: list[Callable[[uuid.UUID], bool]] = []
_pendings: list[Callable[[uuid.UUID], bool]] = []


def register_usage(limit_key: str, fn: Callable[[uuid.UUID], int]) -> None:
    _usage[limit_key] = fn


def usage_providers() -> dict[str, Callable[[uuid.UUID], int]]:
    return dict(_usage)


def register_open_operations(fn: Callable[[uuid.UUID], bool]) -> None:
    if fn not in _open_operations:
        _open_operations.append(fn)


def has_open_operations(tenant_id: uuid.UUID) -> bool:
    return any(fn(tenant_id) for fn in _open_operations)


def register_privileged(fn: Callable[[uuid.UUID], bool]) -> None:
    if fn not in _privileged:
        _privileged.append(fn)


def is_privileged(membership_id: uuid.UUID) -> bool:
    return any(fn(membership_id) for fn in _privileged)


def register_pendings(fn: Callable[[uuid.UUID], bool]) -> None:
    if fn not in _pendings:
        _pendings.append(fn)


def has_pendings(membership_id: uuid.UUID) -> bool:
    return any(fn(membership_id) for fn in _pendings)


_notifiers: list[Callable] = []


def register_notifier(fn: Callable) -> None:
    """``fn(tenant_id, key, kind, title, body, severity)``: avisa al restaurante (RN-SUB-2)."""
    if fn not in _notifiers:
        _notifiers.append(fn)


def notify(tenant_id: uuid.UUID, key: str, kind: str, title: str, body: str, severity: str = "info") -> None:
    for fn in _notifiers:
        fn(tenant_id, key, kind, title, body, severity)
