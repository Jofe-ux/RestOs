"""ISO-06 generada desde OpenAPI: todo endpoint con identificador debe responder 404 entre tenants.

Si se añade un endpoint con `{id}` y no se registra aquí, la prueba FALLA: nadie puede publicar una
ruta nueva sin su prueba de aislamiento (docs/MODELO_MULTI_TENANT.md §11).
"""
import yaml
from django.core.management import call_command

# plantilla de ruta -> función que devuelve el id de un recurso del tenant indicado
RESOURCE_OF = {
    "/api/v1/branches/{id}/": lambda tenant: tenant.branches[0].id,
}


def _paths(tmp_path):
    out = tmp_path / "schema.yml"
    call_command("spectacular", file=str(out))
    return yaml.safe_load(out.read_text(encoding="utf-8"))["paths"]


# La API de plataforma no es de ningún restaurante: su aislamiento (una sesión de tenant nunca entra) lo prueba
# tests/test_platform_api.py recorriendo TODAS sus rutas.
PLATFORM_PREFIX = "/api/v1/platform/"


def test_todo_endpoint_con_id_esta_cubierto(tmp_path):
    detail = {p for p in _paths(tmp_path) if "{" in p and not p.startswith(PLATFORM_PREFIX)}
    missing = detail - set(RESOURCE_OF)
    assert not missing, f"Endpoints con identificador sin prueba ISO-06: {sorted(missing)}"
    assert set(RESOURCE_OF) <= detail, "RESOURCE_OF contiene rutas que ya no existen"


def test_iso06_el_id_de_otro_tenant_siempre_responde_404(tmp_path, make_tenant, api_client_for):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    client = api_client_for(a)
    paths = _paths(tmp_path)
    for template, resource in RESOURCE_OF.items():
        methods = {m for m in paths[template] if m in {"get", "put", "patch", "delete"}}
        assert methods, template
        own = template.replace("{id}", str(resource(a)))
        foreign = template.replace("{id}", str(resource(b)))
        for method in methods:
            call = getattr(client, method)
            kwargs = {"format": "json"} if method in {"put", "patch"} else {}
            body = {} if method in {"put", "patch"} else None
            resp = call(foreign, body, **kwargs) if body is not None else call(foreign)
            assert resp.status_code == 404, f"{method.upper()} {template} con id de otro tenant devolvió {resp.status_code}"
        assert client.get(own).status_code == 200  # control positivo
