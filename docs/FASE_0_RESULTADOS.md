# Fase 0 — Resultados, evidencia y pendientes

Fecha: 2026-11-22. **La fase 0 NO se da por cerrada**: quedan los pendientes del §5 y falta tu revisión (criterio de salida de la etapa).

## 1. Qué existe y cómo se verificó

| # | Entregable | Evidencia (ejecutada) | Estado |
|---|---|---|---|
| 1 | Monorepo (`backend/`, `frontend/`, `infra/`, `docs/`) y `git init` | Estructura creada; sin commits | Hecho |
| 2 | Docker local: PostgreSQL 16, Redis 7, backend (uvicorn) | `docker compose up`: db y redis *healthy*; `/api/v1/health/ready/` → `{"status":"ready","database":"ok","redis":"ok"}` | Hecho |
| 3 | Proyecto Django 5.2, dos alias de BD, ASGI, Celery (solo configuración) | Migraciones aplicadas; `makemigrations --check`: sin cambios | Hecho |
| 4 | Proyecto React (Vite, TypeScript, Tailwind 3, React Router, TanStack Query, i18n, PWA) | `typecheck`, `lint`, `test` (7), `build` OK; `sw.js` generado | Hecho |
| 5 | Variables de entorno | `.env.example`, `scripts/init-env.py`; `.env` ignorado por git | Hecho |
| 6 | PostgreSQL y roles | Consulta a `pg_roles`: 6 roles, ninguno superusuario ni `BYPASSRLS` | Hecho |
| 7 | Primeras migraciones | `tenants` (plataforma), `branches`, `memberships`, `branch_settings` | Hecho |
| 8 | RLS y contexto multi-tenant | Ver §2 | Hecho (alcance de §3) |
| 9 | Shells del restaurante y de superadmin | Capturas en el navegador: ambos cargan con el menú agrupado y "Servidor: conectado" (backend real vía proxy) | Hecho (solo escritorio) |
| 10 | Tokens y componentes de Stitch | Tokens de `DESIGN.md` en `tailwind.config.ts` (probados); `Icon`, `StatusChip`, `PageHeader`, `StatCard` | Parcial: faltan `DataTable`, `PinPad`, `ApprovalDialog`, `TicketCard`, `ConnectivityBanner` |
| 11 | Pruebas automatizadas | Backend 30 pruebas (29 siempre + 1 solo con PgBouncer: 29 pasan y 1 se omite en modo directo, 30 pasan con PgBouncer); frontend 7 | Hecho |
| 12 | OpenAPI y CI | Esquema válido con `--fail-on-warn`, versionado y comparado en una prueba; `ci.yml` con sintaxis válida | Parcial: **el CI no se ejecutó en GitHub** |
| 13 | Dos restaurantes ficticios | `seed_demo_tenants` + `test_two_tenants` | Hecho |

## 2. Prueba fundamental de la fase 0

| Criterio solicitado | Prueba | Resultado |
|---|---|---|
| Se pueden crear dos tenants | `test_two_tenants`, fixture `make_tenant` | Pasa |
| Datos independientes | ISO-02 (SQL y ORM); el código `CAL` existe en ambos sin conflicto | Pasa |
| Petición autenticada de A no consulta B | `test_api_a_solo_ve_lo_de_a_y_el_id_de_b_responde_404`; también con el filtro del ORM **desactivado** (RLS sola) | Pasa |
| Petición sin tenant no ve datos de negocio | ISO-03 (SQL), ORM (`TenantContextMissing`), API (401) | Pasa |
| La conexión reutilizada no conserva el contexto | ISO-12 en SQL, sobre HTTP (mismo `pg_backend_pid`, también tras una petición que falla) y a través de PgBouncer (misma conexión de servidor reutilizada por clientes distintos) | Pasa |
| Restricciones con SQL directo y el rol de aplicación | `test_iso_sql.py`: ISO-01, 02, 03, 04, 05, 11, 13, 16, 22 con `psycopg` y `restoos_app`/`restoos_platform` | Pasa |
| Los shells cargan | Pruebas de Vitest y capturas en el navegador | Pasa |
| Límites entre módulos | `lint-imports`: 3 contratos cumplidos; control negativo: una violación temporal los rompe | Pasa |

**Control negativo de RLS.** Se desactivó `ROW LEVEL SECURITY` en `branches` en la base de pruebas: **10 pruebas fallaron**; al restaurarla, las 23 pruebas de aquel momento pasaron. Las pruebas detectan la ausencia de la protección.

## 3. Cobertura de las pruebas ISO de MODELO_MULTI_TENANT §11

| Estado | Pruebas |
|---|---|
| Implementadas | ISO-01, 02, 03, 04, 05, 11, 12 (SQL, HTTP y pooler), 13, 16, 22 |
| Implementadas **parcialmente** | ISO-06 (solo `branches`, no generada por endpoint), ISO-07 (cabeceras ignoradas; sin `branch_id` aún) |
| Pendientes (se construyen con su funcionalidad) | ISO-08 y 15 (WebSocket y caché), ISO-09 (Celery), ISO-10 (exportaciones), ISO-14 (QR), ISO-17 a 21 y 23 a 29 (funciones puente, aprovisionamiento, identidad, inicio de sesión) |

## 4. Decisiones adicionales de implementación

| ID | Decisión | Motivo |
|---|---|---|
| D-01 | El middleware abre su propia `transaction.atomic()` para las peticiones con sesión de tenant; `ATOMIC_REQUESTS` queda en falso | `ATOMIC_REQUESTS` envuelve la vista, no el middleware, y `set_config(..., true)` solo vive dentro de la transacción |
| D-02 | Una respuesta con estado ≥ 400 revierte la transacción de la petición | DRF convierte excepciones en respuestas y no dispararía la reversión |
| D-03 | Las migraciones se aplican con `config.settings.migrate` (rol propietario) y solo en el alias `default` | La aplicación no tiene DDL; evita aplicar dos veces |
| D-04 | Las pruebas usan los roles reales, base `restoos_test`, y `--ds=config.settings.test` en `pytest.ini` | La variable `DJANGO_SETTINGS_MODULE` del contenedor tenía prioridad y las primeras pruebas escribieron en la base de desarrollo (detectado y limpiado) |
| D-05 | Django sin `contrib.auth`, `contenttypes` ni `sessions` como app; sesiones en Redis con la caché | La identidad es propia (fase 1); no se necesitan tablas de Django |
| D-06 | Claves foráneas compuestas en SQL y `db_constraint=False` en el modelo | Django 5.2 no modela claves compuestas |
| D-07 | UUID v7 con `uuid-utils` | P-08 |
| D-08 | `prepare_threshold=None` cuando `DB_POOLER=1` | Con PgBouncer en modo transacción no se pueden usar sentencias preparadas del servidor |
| D-09 | Tailwind 3 (no 4) con radios y espaciados idénticos a los de las pantallas de Stitch | Las clases de los diseños (`rounded-lg`, `p-space-xl`) dan el mismo resultado visual |
| D-10 | `apps.tenancy.services` es la interfaz pública hacia otros módulos; `.importlinter` permite imports indirectos a través de ella | El linter detectó un uso indebido real (`core` importaba el modelo `Tenant`) |
| D-11 | Material Symbols e Inter se empaquetan con npm (sin CDN) | Funcionamiento sin red y control de versiones |

## 5. Pendientes y límites (no marcados como completos)

1. **El CI no se ha ejecutado en GitHub.** Sus pasos se ejecutaron por separado en local; el YAML solo se validó sintácticamente.
2. **No se hizo ningún commit.** El repositorio está inicializado y los secretos están ignorados.
3. **Shells solo de escritorio**: la barra lateral es fija; no hay navegación móvil ni modo quiosco. Capturas solo a 1440 px.
4. **PWA**: se genera el *service worker* y el manifiesto; **no** se probó la instalación ni el funcionamiento sin conexión en un navegador.
5. **Autenticación real no existe** (fase 1): las pruebas crean sesiones de servidor directamente. Los contextos de tenant en WebSocket y Celery solo están diseñados.
6. **Componentes de Stitch**: solo cuatro componentes básicos; el resto llega con cada módulo.
7. **Versiones muy recientes del frontend** (Vite 8, TypeScript 7, Vitest 5, `vite-plugin-pwa` 2): funcionan en esta instalación pero conviene revisarlas antes de producción.
8. **Rendimiento y concurrencia**: no se midió nada; el contador de eventos por flujo (TIEMPO_REAL §2.3) no está implementado.
9. **Pruebas ISO pendientes** (ver §3) y las pruebas de integridad por clases (A/B/C) de MODELO_DATOS §16: solo existe la clase F.
10. **Versiones fijadas**: `backend/requirements.lock` se generó dentro de la imagen (Python 3.12); `frontend/package-lock.json` está versionable.
11. **Los diseños HTML siguen sin `screen.png`** para las pantallas nuevas.

## 6. Criterio de salida de la fase 0

Cumplido en lo técnico: base multi-tenant demostrable (§2), shells y límites verificados. Pendiente para cerrar: tu revisión, ejecutar el CI real y decidir el tratamiento de los pendientes del §5 (en especial 3, 4 y 5) antes de autorizar la fase 1.
