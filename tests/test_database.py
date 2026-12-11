"""Pruebas focalizadas contra el único PostgreSQL del proyecto (preparación manual)."""
import subprocess


def admin_sql(statement):
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-X", "-U", "postgres",
         "-d", "servicedesk", "-At", "-v", "ON_ERROR_STOP=1"],
        input=statement, capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def test_application_role_is_not_admin():
    flags = admin_sql("SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                      "rolreplication, rolbypassrls FROM pg_roles "
                      "WHERE rolname = 'servicedesk_app'")
    assert flags == "t|f|f|f|f|f", "Falta el rol de aplicación no administrador"
    assert admin_sql("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r "
                     "ON r.oid=m.member WHERE r.rolname='servicedesk_app'") == "0"
    assert admin_sql("SELECT has_database_privilege('servicedesk_app', 'servicedesk', 'CONNECT'), "
                     "has_schema_privilege('servicedesk_app', 'public', 'USAGE'), "
                     "has_schema_privilege('servicedesk_app', 'public', 'CREATE')") == "t|t|t"


def test_incidents_schema_exists():
    assert admin_sql("SELECT to_regclass('public.incidents') IS NOT NULL") == "t", (
        "Falta la primera migración: incidents no existe")
    assert admin_sql("SELECT tableowner FROM pg_tables WHERE schemaname='public' "
                     "AND tablename='incidents'") == "servicedesk_app"
    columns = admin_sql("SELECT string_agg(column_name, ',' ORDER BY ordinal_position) "
                        "FROM information_schema.columns WHERE table_schema='public' "
                        "AND table_name='incidents'")
    assert columns == "id,title,description,priority,status,created_at,updated_at"
    assert admin_sql("SELECT count(*) FROM information_schema.columns "
                     "WHERE table_schema='public' AND table_name='incidents' "
                     "AND is_nullable='NO'") == "7"
    assert admin_sql("SELECT count(*) FROM information_schema.columns "
                     "WHERE table_schema='public' AND table_name='incidents' "
                     "AND data_type='timestamp with time zone'") == "2"


def test_application_crud_and_repeated_upgrade_preserve_record():
    """Una sola fila propia; limpieza selectiva aun si falla la comprobación."""
    import sys
    from uuid import uuid4
    from sqlalchemy import delete, select
    from sqlalchemy.orm import Session
    from app.db import make_engine
    from app.models import Incident

    engine = make_engine()
    marker = "h2-1-test-" + uuid4().hex
    incident_id = None
    try:
        with Session(engine) as session:
            incident = Incident(title=marker, description="Registro temporal de verificación")
            session.add(incident)
            session.flush()
            incident_id = incident.id
            assert incident.status == "open" and incident.priority == "medium"
            assert incident.created_at == incident.updated_at
            assert incident.created_at.utcoffset().total_seconds() == 0
            created = incident.created_at
            session.commit()
        for _ in range(2):
            result = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                capture_output=True, text=True,
            )
            assert result.returncode == 0, "Falló upgrade head repetido"
        with Session(engine) as session:
            incident = session.scalar(select(Incident).where(Incident.id == incident_id))
            assert incident.title == marker and incident.created_at == created
            incident.status = "in_progress"
            incident.priority = "high"
            session.flush()
            session.refresh(incident)
            assert incident.updated_at > created
            assert incident.status == "in_progress" and incident.priority == "high"
            session.rollback()
        with Session(engine) as session:
            incident = session.get(Incident, incident_id)
            assert incident.status == "open" and incident.priority == "medium"
        assert admin_sql("SELECT version_num FROM public.alembic_version") == "0001_incidents"
    finally:
        with engine.begin() as connection:
            connection.execute(delete(Incident).where(Incident.id == incident_id, Incident.title == marker))
        engine.dispose()
    assert admin_sql("SELECT count(*) FROM incidents WHERE title='" + marker + "'") == "0"


def test_database_constraints_and_server_defaults():
    from datetime import datetime, timezone
    import pytest
    from sqlalchemy import insert
    from sqlalchemy.exc import IntegrityError
    from app.db import make_engine
    from app.models import Incident

    engine = make_engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                for status, priority in zip(
                    ("open", "in_progress", "resolved", "closed"),
                    ("low", "medium", "high", "critical"), strict=True,
                ):
                    row = connection.execute(insert(Incident).values(
                        title="h2-1-rollback", description="Temporal", status=status, priority=priority,
                    ).returning(Incident.created_at, Incident.updated_at)).one()
                    assert row.created_at == row.updated_at
                    assert row.created_at.utcoffset().total_seconds() == 0
                invalid = [
                    {"status": "invalid"}, {"priority": "invalid"},
                    {"title": None}, {"description": None}, {"status": None}, {"priority": None},
                    {"created_at": None}, {"updated_at": None},
                    {"created_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
                     "updated_at": datetime(2026, 1, 1, tzinfo=timezone.utc)},
                ]
                for override in invalid:
                    with pytest.raises(IntegrityError):
                        with connection.begin_nested():
                            connection.execute(insert(Incident).values(
                                {"title": "h2-1-rollback", "description": "Temporal", **override}))
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
    assert admin_sql("SELECT count(*) FROM incidents WHERE title='h2-1-rollback'") == "0"
