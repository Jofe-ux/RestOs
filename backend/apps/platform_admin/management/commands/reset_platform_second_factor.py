"""Nuevo segundo factor para una cuenta de plataforma (docs/RECUPERACION_SEGUNDO_FACTOR.md §3)."""
from django.core.management.base import BaseCommand, CommandError

from apps.platform_admin import services
from apps.platform_admin.models import PlatformUser


class Command(BaseCommand):
    help = "Genera un segundo factor nuevo para una cuenta de plataforma y cierra sus sesiones."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--reason", required=True)

    def handle(self, *args, **opts):
        if not opts["reason"].strip():
            raise CommandError("El motivo es obligatorio.")
        try:
            uri = services.reset_second_factor(opts["email"], actor="consola", reason=opts["reason"])
        except PlatformUser.DoesNotExist as exc:
            raise CommandError("No existe una cuenta de plataforma con ese correo.") from exc
        self.stdout.write("Registra este segundo factor; no se vuelve a mostrar:")
        self.stdout.write(uri)
