"""Generador de SQL para tablas de tenant (RLS, clave compuesta, privilegios).

Se usa en las migraciones: ``migrations.RunSQL(**tenant_table(...))``.
Clases de integridad (MODELO_DATOS §16): F = configuración con auditoría. Las clases A y B llegan
con sus módulos y añaden triggers y privilegios por columna.
"""
from __future__ import annotations

TENANT_PREDICATE = "tenant_id = current_tenant_id()"


def tenant_table(
    table: str,
    *,
    grants: tuple[str, ...] = ("SELECT", "INSERT", "UPDATE"),
    composite_fks: tuple[tuple[str, str, str], ...] = (),
) -> dict:
    """Devuelve ``{"sql": [...], "reverse_sql": [...]}`` para ``RunSQL``.

    ``composite_fks``: tuplas ``(columna_hija, tabla_padre, nombre_restricción)``; crea
    ``FOREIGN KEY (tenant_id, columna) REFERENCES padre (tenant_id, id)``.
    """
    q = f'"{table}"'
    sql = [
        f"ALTER TABLE {q} ADD CONSTRAINT {table}_tenant_id_id_uniq UNIQUE (tenant_id, id)",
        f"ALTER TABLE {q} ADD CONSTRAINT {table}_tenant_fk FOREIGN KEY (tenant_id) REFERENCES tenants (id)",
        f"ALTER TABLE {q} ALTER COLUMN tenant_id SET DEFAULT current_tenant_id()",
    ]
    for column, parent, name in composite_fks:
        sql.append(
            f'ALTER TABLE {q} ADD CONSTRAINT {name} FOREIGN KEY (tenant_id, "{column}") '
            f'REFERENCES "{parent}" (tenant_id, id)'
        )
    sql += [
        f"ALTER TABLE {q} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {q} FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY tenant_select ON {q} FOR SELECT USING ({TENANT_PREDICATE})",
        f"CREATE POLICY tenant_insert ON {q} FOR INSERT WITH CHECK ({TENANT_PREDICATE})",
    ]
    if "UPDATE" in grants:  # las tablas de solo inserción (clase A) no tienen política de UPDATE
        sql.append(f"CREATE POLICY tenant_update ON {q} FOR UPDATE USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})")
    if "DELETE" in grants:
        sql.append(f"CREATE POLICY tenant_delete ON {q} FOR DELETE USING ({TENANT_PREDICATE})")
    sql += [
        f"REVOKE ALL ON {q} FROM PUBLIC",
        f"GRANT {', '.join(g for g in grants if g != 'UPDATE_COLUMNS')} ON {q} TO restoos_app",
    ]
    return {"sql": sql, "reverse_sql": []}
