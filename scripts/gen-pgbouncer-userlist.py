"""Genera infra/pgbouncer/userlist.txt a partir de .env (archivo ignorado por git; solo desarrollo)."""
import pathlib

root = pathlib.Path(__file__).resolve().parent.parent
env = dict(line.split("=", 1) for line in (root / ".env").read_text(encoding="utf-8").splitlines() if "=" in line and not line.startswith("#"))
rows = [
    (env["DB_OWNER_USER"], env["RESTOOS_OWNER_PASSWORD"]),
    (env["DB_APP_USER"], env["RESTOOS_APP_PASSWORD"]),
    (env["DB_PLATFORM_USER"], env["RESTOOS_PLATFORM_PASSWORD"]),
]
out = root / "infra" / "pgbouncer" / "userlist.txt"
out.write_text("".join(f'"{u}" "{p}"\n' for u, p in rows), encoding="utf-8")
print(f"Escrito {out}")
