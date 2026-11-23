"""Contenido seguro de la auditoría (SEGURIDAD §8.5).

Lista PERMITIDA por entidad (por defecto no se audita ningún campo), lista de exclusión por patrones como
defensa adicional, enmascarado de datos personales y límite de tamaño.
"""
from __future__ import annotations

import json
import re

MAX_BYTES = 8 * 1024
FORBIDDEN = re.compile(r"(password|passwd|pin|secret|token|key|hash|totp|mfa|cvv|card)", re.IGNORECASE)
MASKED = re.compile(r"(phone|telefono|document|national_id|email|correo|address|direccion)", re.IGNORECASE)

_AUDIT_FIELDS: dict[str, frozenset[str]] = {}


def register_auditable(entity_type: str, fields: set[str] | frozenset[str]) -> None:
    _AUDIT_FIELDS[entity_type] = frozenset(fields)


def allowed_fields(entity_type: str) -> frozenset[str]:
    return _AUDIT_FIELDS.get(entity_type, frozenset())


def mask(value):
    text = str(value)
    return "****" + text[-4:] if len(text) > 4 else "****"


def sanitize_changes(entity_type: str, before: dict | None, after: dict | None) -> dict:
    """Devuelve ``{campo: [antes, después]}`` solo con los campos permitidos y modificados."""
    before, after = before or {}, after or {}
    allowed = allowed_fields(entity_type)
    out: dict[str, list] = {}
    for field in sorted(set(before) | set(after)):
        if field not in allowed or FORBIDDEN.search(field):
            continue
        old, new = before.get(field), after.get(field)
        if old == new:
            continue
        if MASKED.search(field):
            old, new = (mask(old) if old is not None else None), (mask(new) if new is not None else None)
        out[field] = [old, new]
    raw = json.dumps(out, default=str)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        return {"_truncated": True, "fields": sorted(out)[:50]}
    return json.loads(raw)
