"""Crea una cuenta de plataforma. El segundo factor es obligatorio: se muestra UNA vez para registrarlo.

    python manage.py create_platform_user --email ana@ejemplo.test --role superadmin

La contraseña se pide por teclado (o por la entrada estándar con ``--password-stdin``); nunca como argumento.
"""
import getpass
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from apps.platform_admin import services
from apps.platform_admin.models import PlatformUser


class Command(BaseCommand):
    help = "Crea un usuario de plataforma con segundo factor TOTP."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--role", default="superadmin", choices=PlatformUser.Role.values)
        parser.add_argument("--password-stdin", action="store_true")

    def handle(self, *args, **opts):
        if opts["password_stdin"]:
            password = sys.stdin.readline().rstrip("\r\n")
        else:
            password = getpass.getpass("Contraseña (mínimo 12 caracteres): ")
            if password != getpass.getpass("Repite la contraseña: "):
                raise CommandError("Las contraseñas no coinciden.")
        try:
            user, uri = services.create_user(opts["email"], password, opts["role"], actor="consola")
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        except IntegrityError as exc:
            raise CommandError("Ya existe una cuenta de plataforma con ese correo.") from exc
        self.stdout.write(f"Cuenta de plataforma creada ({user.role}).")
        self.stdout.write("Registra este segundo factor en tu aplicación de autenticación; no se vuelve a mostrar:")
        self.stdout.write(uri)
