"""Preparación manual: rol fijo de aplicación, sin leer el secreto administrador."""
from pathlib import Path
import os
import secrets
import subprocess
import sys

import psycopg

ROOT = Path(__file__).resolve().parents[1]
SECRET = ROOT / "secrets/app-db-password"
PSQL = ["docker", "compose", "exec", "-T", "db", "psql", "-X", "-U", "postgres",
        "-d", "servicedesk", "-At", "-v", "ON_ERROR_STOP=1"]


def command(args, data=None):
    result = subprocess.run(args, input=data, text=True, capture_output=True, cwd=ROOT)
    if result.returncode:
        # Nunca propagar stderr/SQL/credenciales desde herramientas externas.
        raise RuntimeError("Falló la preparación de PostgreSQL; comprobar servicio y permisos")
    return result.stdout.strip()


def bootstrap():
    flags = command(PSQL, "SELECT rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,"
                    "rolreplication,rolbypassrls FROM pg_roles WHERE rolname='servicedesk_app';")
    if flags:
        memberships = command(PSQL, "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r "
                              "ON r.oid=m.member WHERE r.rolname='servicedesk_app';")
        if flags != "t|f|f|f|f|f" or memberships != "0":
            raise RuntimeError("Se rechaza un rol preexistente privilegiado o con membresías")
        if not SECRET.is_file():
            raise RuntimeError("Rol preexistente sin secreto local; no se modifican permisos")
    directory = SECRET.parent
    if directory.is_symlink() or not directory.is_dir() or directory.stat().st_mode & 0o077:
        raise RuntimeError("Preparar previamente secrets como directorio privado 0700")
    if SECRET.is_symlink():
        raise RuntimeError("El secreto no puede ser un enlace simbólico")
    if not SECRET.exists():
        fd = os.open(SECRET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_urlsafe(32) + "\n")
    if SECRET.stat().st_mode & 0o077:
        raise RuntimeError("El secreto debe ser privado (0600)")
    password = SECRET.read_text().rstrip("\r\n")
    if not password or "\n" in password or "\r" in password:
        raise RuntimeError("El secreto debe contener una única línea no vacía")
    if not flags:
        command(PSQL, "CREATE ROLE servicedesk_app LOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS;")
        # psql cifra la contraseña antes de enviarla al servidor, sin SQL en claro.
        command(PSQL + ["-c", "\\password servicedesk_app"], password + "\n" + password + "\n")
    container = command(["docker", "compose", "ps", "-q", "db"])
    host = command(["docker", "inspect", "--format",
                    "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", container])
    try:
        with psycopg.connect(host=host, dbname="servicedesk", user="servicedesk_app",
                             password=password, connect_timeout=5) as connection:
            assert connection.execute("SELECT current_user").fetchone()[0] == "servicedesk_app"
    except psycopg.Error:
        raise RuntimeError("No se pudo validar el secreto de aplicación; no se amplían permisos") from None
    command(PSQL, "GRANT CONNECT ON DATABASE servicedesk TO servicedesk_app; "
            "GRANT USAGE, CREATE ON SCHEMA public TO servicedesk_app;")
    print("Rol servicedesk_app preparado; secreto local conservado, sin rotación")


if __name__ == "__main__":
    try:
        bootstrap()
    except (RuntimeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
