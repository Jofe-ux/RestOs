"""Genera .env a partir de .env.example con secretos aleatorios (solo desarrollo local).

Uso: python scripts/init-env.py [--force]
"""
import pathlib
import re
import secrets
import sys

root = pathlib.Path(__file__).resolve().parent.parent
src = root / ".env.example"
dst = root / ".env"
if dst.exists() and "--force" not in sys.argv:
    print(".env ya existe; use --force para regenerarlo (esto invalida los volúmenes de base de datos existentes).")
    sys.exit(0)
text = src.read_text(encoding="utf-8")
text = re.sub(r"change-me-\w+", lambda m: secrets.token_hex(16), text)
dst.write_text(text, encoding="utf-8")
print(f"Escrito {dst}")
