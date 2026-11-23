"""Clases de integridad de tabla (docs/MODELO_DATOS.md §16).

* Clase A (solo inserción): ``append_only`` -> trigger que rechaza UPDATE y DELETE incluso al propietario
  de la tabla, más ``REVOKE`` de UPDATE, DELETE y TRUNCATE al rol de aplicación y política RLS sin UPDATE.
* Clase B (transición controlada): ``controlled_columns`` (permiso de UPDATE solo en esas columnas) y
  ``allowed_transitions`` (trigger que valida el cambio de estado contra una lista de pares permitidos).

``forbid_mutation()`` se crea una vez en la migración tenancy.0002.
"""
from __future__ import annotations


def append_only(table: str) -> list[str]:
    return [
        f'CREATE TRIGGER "{table}_append_only" BEFORE UPDATE OR DELETE ON "{table}" '
        "FOR EACH ROW EXECUTE FUNCTION forbid_mutation()",
        f'REVOKE UPDATE, DELETE, TRUNCATE ON "{table}" FROM restoos_app',
    ]


def controlled_columns(table: str, columns: tuple[str, ...]) -> list[str]:
    cols = ", ".join(f'"{c}"' for c in columns)
    return [f'REVOKE UPDATE ON "{table}" FROM restoos_app', f'GRANT UPDATE ({cols}) ON "{table}" TO restoos_app']


def allowed_transitions(table: str, column: str, transitions: dict[str, tuple[str, ...]]) -> list[str]:
    """Trigger BEFORE UPDATE: ``column`` solo puede cambiar siguiendo ``transitions`` (estado -> destinos permitidos)."""
    pairs = ", ".join(f"('{src}', '{dst}')" for src, dsts in transitions.items() for dst in dsts)
    fn = f"{table}_check_{column}_transition"
    return [
        f"""
        CREATE FUNCTION {fn}() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW."{column}" IS DISTINCT FROM OLD."{column}"
             AND (OLD."{column}", NEW."{column}") NOT IN ({pairs}) THEN
            RAISE EXCEPTION 'transición no permitida en {table}.{column}: % -> %', OLD."{column}", NEW."{column}"
              USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END $$
        """,
        f'CREATE TRIGGER "{table}_{column}_transitions" BEFORE UPDATE ON "{table}" FOR EACH ROW EXECUTE FUNCTION {fn}()',
    ]
