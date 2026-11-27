"""TOTP (RFC 6238: SHA-1, 6 dígitos, 30 s) y cifrado del secreto en reposo."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

PERIOD = 30
DIGITS = 6
WINDOW = 1  # pasos de tolerancia por desfase de reloj


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def matching_step(secret: str, code: str, timestamp: float, after_step: int) -> int | None:
    """Paso de tiempo que coincide y es POSTERIOR a ``after_step`` (un código no se usa dos veces)."""
    if len(code) != DIGITS or not code.isascii() or not code.isdigit():
        return None
    current = int(timestamp // PERIOD)
    found = None
    for step in range(current - WINDOW, current + WINDOW + 1):
        if hmac.compare_digest(code_at(secret, step), code) and step > after_step:
            found = step
    return found


def provisioning_uri(secret: str, email: str) -> str:
    return f"otpauth://totp/RestoOS:{quote(email)}?secret={secret}&issuer=RestoOS&digits={DIGITS}&period={PERIOD}"


def _fernet() -> Fernet:
    # Clave derivada de SECRET_KEY: rotarla obliga a registrar de nuevo el segundo factor.
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"restoos-totp-v1").derive(
        settings.SECRET_KEY.encode()
    )
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
