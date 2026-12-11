"""Comprobaciones mínimas de la configuración de clase."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]

def test_compose_has_one_simple_database_with_healthcheck_and_persistence():
    text = (ROOT / "compose.yaml").read_text()
    config = yaml.safe_load(text)
    assert set(config["services"]) == {"db"}
    assert not any(key.startswith("x-") for key in config)
    assert "&database" not in text and "*database" not in text
    db = config["services"]["db"]
    assert "profiles" not in db
    assert not db.get("ports")
    assert db["environment"]["POSTGRES_DB"] == "servicedesk"
    assert db["environment"]["POSTGRES_PASSWORD_FILE"] == "/run/secrets/db-password"
    assert db["secrets"] == ["db-password"]
    assert set(config["secrets"]) == {"db-password"}
    assert db["volumes"][0]["target"] == "/var/lib/postgresql"
    assert db["healthcheck"]["test"] == ["CMD-SHELL", "pg_isready -U postgres -d servicedesk"]


def test_git_ignores_private_resources_and_original_markdown_but_not_readme():
    import subprocess
    ignored = ["secrets/db-dev-password", "data/example", ".venv/example",
               "ingenieria-de-servicios-practica-individual-2026-2027.md"]
    tracked_candidates = ["README.md"]
    for name in ignored:
        result = subprocess.run(["git", "check-ignore", "-q", "--", name], cwd=ROOT)
        assert result.returncode == 0, f"No está excluido: {name}"
    for name in tracked_candidates:
        result = subprocess.run(["git", "check-ignore", "-q", "--", name], cwd=ROOT)
        assert result.returncode == 1, f"Documentación propia ignorada: {name}"
