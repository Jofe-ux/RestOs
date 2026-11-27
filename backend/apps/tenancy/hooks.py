"""Ganchos "antes del COMMIT".

Django no tiene un gancho previo al COMMIT; el outbox necesita asignar su secuencia como ÚLTIMO bloqueo de la
transacción (TIEMPO_REAL §2.1, ARQUITECTURA §7.3). Los puntos de entrada que abren la transacción
(``tenant_context`` y el middleware) llaman a ``run_pre_commit`` solo si el cuerpo terminó sin error.
"""
from __future__ import annotations

from collections.abc import Callable

_pre_commit: list[Callable[[str], None]] = []


def register_pre_commit(fn: Callable[[str], None]) -> None:
    if fn not in _pre_commit:
        _pre_commit.append(fn)


def run_pre_commit(using: str = "default") -> None:
    for fn in list(_pre_commit):
        fn(using)


_reset: list[Callable[[], None]] = []


def register_reset(fn: Callable[[], None]) -> None:
    """Estado por transacción que debe limpiarse al empezar y al terminar (también si hubo error)."""
    if fn not in _reset:
        _reset.append(fn)


def run_reset() -> None:
    for fn in list(_reset):
        fn()


_session_checks: list[Callable] = []


def register_session_check(fn: Callable) -> None:
    """``fn(request) -> bool``: comprobación adicional de una sesión de restaurante, ya dentro de su contexto."""
    if fn not in _session_checks:
        _session_checks.append(fn)


def session_is_valid(request) -> bool:
    return all(fn(request) for fn in _session_checks)
