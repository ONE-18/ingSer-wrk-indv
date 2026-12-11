"""Configuración sin conectar a PostgreSQL ni imprimir contraseñas."""
from pathlib import Path
import pytest


def test_database_url_uses_app_role_and_password_file(tmp_path, monkeypatch):
    import app.db as db
    secret = tmp_path / "app-password"
    secret.write_text("test-only:@/%value\n")
    for key in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
    url = db.database_url()
    assert (url.drivername, url.host, url.port, url.database, url.username) == (
        "postgresql+psycopg", "db", 5432, "servicedesk", "servicedesk_app")
    assert url.password == "test-only:@/%value"
    assert "test-only" not in str(url)
    monkeypatch.setenv("DB_HOST", "172.20.0.2")
    assert db.database_url().host == "172.20.0.2"
    engine = db.make_engine()
    assert engine.hide_parameters and not engine.echo
    engine.dispose()


def test_database_url_rejects_admin_and_missing_or_empty_secret(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setenv("DB_USER", "postgres")
    with pytest.raises(ValueError, match="servicedesk_app"):
        db.database_url()
    monkeypatch.delenv("DB_USER")
    secret = tmp_path / "missing"
    monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
    with pytest.raises(ValueError, match="secreto"):
        db.database_url()
    secret.write_text("\n")
    with pytest.raises(ValueError, match="secreto"):
        db.database_url()


def test_default_password_path_is_project_relative(monkeypatch, tmp_path):
    import app.db as db
    monkeypatch.delenv("DB_PASSWORD_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    assert db.PASSWORD_FILE == Path(db.__file__).resolve().parents[1] / "secrets/app-db-password"
