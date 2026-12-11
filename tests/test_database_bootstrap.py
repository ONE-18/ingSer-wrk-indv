"""Salvaguardas del bootstrap sin cambiar privilegios de roles reales."""
import pytest
from scripts import init_app_db as bootstrap


@pytest.mark.parametrize("flags,memberships", [("t|t|f|f|f|f", "0"), ("t|f|f|f|f|f", "1")])
def test_refuses_existing_privileged_or_member_role(tmp_path, monkeypatch, flags, memberships):
    monkeypatch.setattr(bootstrap, "SECRET", tmp_path / "app-db-password")
    calls = []

    def command(args, data=None):
        calls.append(data)
        return memberships if "pg_auth_members" in data else flags

    monkeypatch.setattr(bootstrap, "command", command)
    with pytest.raises(RuntimeError, match="privilegiado"):
        bootstrap.bootstrap()
    assert len(calls) == 2
    assert all("GRANT" not in query and "ALTER" not in query for query in calls)
    assert not bootstrap.SECRET.exists()


def test_refuses_existing_role_without_local_secret(tmp_path, monkeypatch):
    monkeypatch.setattr(bootstrap, "SECRET", tmp_path / "app-db-password")
    calls = []

    def command(args, data=None):
        calls.append(data)
        return "0" if "pg_auth_members" in data else "t|f|f|f|f|f"

    monkeypatch.setattr(bootstrap, "command", command)
    with pytest.raises(RuntimeError, match="sin secreto local"):
        bootstrap.bootstrap()
    assert len(calls) == 2
    assert not bootstrap.SECRET.exists()
