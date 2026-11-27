# RestoOS (nombre provisional)

Plataforma SaaS multi-restaurante. Monolito modular: **Django + DRF + Channels + Celery** (backend), **React + Vite + TypeScript + Tailwind** (frontend, PWA), **PostgreSQL** con Row-Level Security y **Redis**.

**Estado: Fase 0 (fundamentos).** Hay una base multi-tenant demostrable y los dos shells visuales. No hay módulos de restaurante implementados. Resultados y límites: [docs/FASE_0_RESULTADOS.md](docs/FASE_0_RESULTADOS.md).

## Estructura

```
backend/    Django (apps/tenancy = base multi-tenant, apps/core = primeras entidades) y pruebas
frontend/   React + Vite: shells del restaurante y de superadmin, tokens de Stitch, PWA
infra/      Inicialización de PostgreSQL (roles) y PgBouncer (perfil opcional)
docs/       Especificación maestra (leer docs/README.md)
stitch_saas_restaurant_management_platform_ux_ui/   Diseños de referencia (HTML)
```

## Requisitos

Docker Desktop y Node.js 24 (para el frontend). Python solo hace falta dentro del contenedor.

## Puesta en marcha (PowerShell)

```powershell
python scripts/init-env.py                       # genera .env con contraseñas aleatorias (solo desarrollo)
docker compose up -d db redis                    # PostgreSQL con roles y Redis
docker compose build backend
docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.migrate backend python manage.py migrate
docker compose up -d backend                     # API en http://localhost:8000  (docs: /api/docs/)
docker compose run --rm backend python manage.py seed_demo_tenants   # dos restaurantes ficticios
cd frontend; npm install; npm run dev            # http://localhost:5173
```

Las migraciones se ejecutan **como `restoos_owner`** (DDL); en ejecución la aplicación usa `restoos_app` (sujeto a RLS) y `restoos_platform` (solo tablas de plataforma). Ningún rol tiene `BYPASSRLS`.

### Cuenta de superadministrador

```powershell
docker compose run --rm backend python manage.py create_platform_user --email superadmin@ejemplo.test
```

Pide la contraseña por teclado y muestra una sola vez la dirección `otpauth://` para registrar el segundo factor. La consola está en `http://localhost:5173/admin`. La API está bajo `/api/v1/platform/` (ver `/api/docs/`).

### Alta de un restaurante (desarrollo)

```powershell
docker compose run --rm backend python manage.py provision_tenant --slug mi-local --name "Mi Local" --plan "Plan local" --create-plan --admin-name "Ana" --admin-email ana@ejemplo.test --key alta-001
```

El correo con el enlace de invitación se imprime en la consola. Con el frontend en marcha (`npm run dev`), abre ese enlace para definir la contraseña y entra por `http://localhost:5173/ingresar`.

El propietario y el administrador deben activar la verificación en dos pasos (`/seguridad`) la primera vez que entran; sin ella no tienen permisos. Los correos de invitación y de recuperación se imprimen en `docker compose logs backend`.

### Si la base ya existía antes del aprovisionamiento

El script de roles solo corre al crear el volumen. En un volumen anterior hay que crear lo nuevo una vez (o borrar el volumen):

```powershell
docker compose exec db psql -U postgres -c "CREATE ROLE restoos_invitations NOLOGIN NOSUPERUSER NOBYPASSRLS; GRANT restoos_auth, restoos_provisioner, restoos_maintenance, restoos_invitations TO restoos_owner;"
```
```powershell
docker compose exec db psql -U postgres -d restoos -c "GRANT USAGE ON SCHEMA public TO restoos_invitations;"
```
```powershell
docker compose exec db psql -U postgres -d restoos_test -c "GRANT USAGE ON SCHEMA public TO restoos_invitations;"
```

Una base creada antes del reporte de pagos necesita además el rol `restoos_billing`:

```powershell
docker compose exec db psql -U postgres -c "CREATE ROLE restoos_billing NOLOGIN NOSUPERUSER NOBYPASSRLS; GRANT restoos_billing TO restoos_owner;"
```
```powershell
docker compose exec db psql -U postgres -d restoos -c "GRANT USAGE ON SCHEMA public TO restoos_billing;"
```
```powershell
docker compose exec db psql -U postgres -d restoos_test -c "GRANT USAGE ON SCHEMA public TO restoos_billing;"
```

### Tareas en segundo plano

Evaluación de suscripciones, reintento de invitaciones y publicación de avisos en vivo:

```powershell
docker compose up -d worker beat
```

## Pruebas y comprobaciones

```powershell
docker compose run --rm backend pytest           # aislamiento (SQL directo, ORM, API), arquitectura, OpenAPI
docker compose run --rm backend lint-imports     # límites entre módulos
docker compose run --rm backend ruff check .
cd frontend; npm run lint; npm run typecheck; npm test; npm run build
```

### PgBouncer (validación posterior, modo transacción)

```powershell
python scripts/gen-pgbouncer-userlist.py
docker compose --profile pooler up -d pgbouncer
docker compose run --rm -e DB_HOST=pgbouncer -e DB_PORT=6432 -e DB_POOLER=1 backend pytest
```

## Reglas del repositorio

1. Toda tabla de tenant nace con RLS y su prueba (docs/MODELO_MULTI_TENANT.md §3 y §11).
2. Los módulos solo dependen de la interfaz pública de otros (`.importlinter`).
3. Nada se marca como terminado sin una prueba que lo demuestre.
4. `.env` y `infra/pgbouncer/userlist.txt` no se versionan.
