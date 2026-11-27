"""Alta de un restaurante desde la consola, mientras no exista la API del superadministrador.

    python manage.py provision_tenant --slug mi-local --name "Mi Local" --plan Básico \
        --admin-name "Ana" --admin-email ana@ejemplo.test --key alta-001

En desarrollo el correo de invitación se imprime en la consola. ``--create-plan`` crea el plan con todos
los módulos y sin límites si no existe (solo con DEBUG: los planes reales son una decisión comercial).
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.billing import services as billing
from apps.billing.models import Module, Plan, PlanModule
from apps.provisioning import services


class Command(BaseCommand):
    help = "Aprovisiona un restaurante y envía la invitación a su propietario."

    def add_arguments(self, parser):
        parser.add_argument("--slug", required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument("--plan", required=True)
        parser.add_argument("--admin-name", required=True)
        parser.add_argument("--admin-email", required=True)
        parser.add_argument("--key", required=True, help="Clave de idempotencia: repetirla no duplica nada.")
        parser.add_argument("--branch-name", default="Principal")
        parser.add_argument("--actor", default="consola")
        parser.add_argument("--create-plan", action="store_true")

    def handle(self, *args, **opts):
        plan = Plan.objects.filter(name=opts["plan"]).first()
        if plan is None:
            if not (opts["create_plan"] and settings.DEBUG):
                raise CommandError(f"No existe el plan «{opts['plan']}».")
            plan = Plan.objects.create(name=opts["plan"])
            for module in Module.objects.filter(is_core=False):
                PlanModule.objects.create(plan=plan, module=module)
            billing.check_plan_modules(plan)
        request = services.Request(
            slug=opts["slug"], trade_name=opts["name"], plan_id=plan.pk, admin_name=opts["admin_name"],
            admin_email=opts["admin_email"], branch_name=opts["branch_name"],
        )
        try:
            job, created = services.provision(request, idempotency_key=opts["key"], actor=opts["actor"])
        except services.ProvisioningError as exc:
            raise CommandError(str(exc)) from exc
        state = services.finish_provisioning(job.pk)
        self.stdout.write(f"Restaurante {job.tenant_id} {'creado' if created else 'ya existía'}; trabajo: {state}")
