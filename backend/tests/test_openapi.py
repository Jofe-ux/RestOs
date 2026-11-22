from django.core.management import call_command
from rest_framework.test import APIClient


def test_el_esquema_openapi_se_genera_y_es_valido(tmp_path):
    out = tmp_path / "schema.yml"
    call_command("spectacular", file=str(out), validate=True, fail_on_warn=False)
    text = out.read_text(encoding="utf-8")
    assert "openapi: 3" in text
    assert "/api/v1/branches/" in text and "/api/v1/health/live/" in text


def test_documentacion_y_salud_son_publicas():
    client = APIClient()
    assert client.get("/api/schema/").status_code == 200
    assert client.get("/api/docs/").status_code == 200
    assert client.get("/api/v1/health/live/").json() == {"status": "live"}
    ready = client.get("/api/v1/health/ready/")
    assert ready.status_code == 200 and ready.json()["database"] == "ok" and ready.json()["redis"] == "ok"


def test_el_esquema_versionado_esta_al_dia(tmp_path):
    """backend/openapi.yml debe coincidir con el esquema generado (regenerar: manage.py spectacular --file openapi.yml)."""
    from pathlib import Path

    out = tmp_path / "schema.yml"
    call_command("spectacular", file=str(out), validate=True, fail_on_warn=True)
    committed = Path(__file__).resolve().parent.parent / "openapi.yml"
    assert committed.read_text(encoding="utf-8") == out.read_text(encoding="utf-8")
