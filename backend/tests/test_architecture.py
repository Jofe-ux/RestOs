"""Los límites entre módulos se verifican automáticamente (P-15, criterio de salida de la fase 0)."""
import subprocess
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_import_linter_contratos_se_cumplen():
    result = subprocess.run(["lint-imports"], cwd=BACKEND, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Contracts: 3 kept, 0 broken" in result.stdout


def test_import_linter_detecta_una_violacion(tmp_path):
    """Control negativo: una violación real hace fallar el contrato (si no, la prueba anterior no probaría nada)."""
    violating = BACKEND / "apps" / "tenancy" / "_violacion_temporal.py"
    violating.write_text("from apps.core import models  # prohibido: tenancy no puede importar módulos de producto\n")
    try:
        result = subprocess.run(["lint-imports"], cwd=BACKEND, capture_output=True, text=True)
    finally:
        violating.unlink()
    assert result.returncode != 0
    assert "BROKEN" in result.stdout
