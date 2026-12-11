"""SQLAlchemy síncrono; configuración diferida, sin credenciales en URLs de texto."""
from pathlib import Path
import os

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase

PASSWORD_FILE = Path(__file__).resolve().parents[1] / "secrets/app-db-password"


class Base(DeclarativeBase):
    pass


def database_url():
    user = os.environ.get("DB_USER", "servicedesk_app")
    if user != "servicedesk_app":
        raise ValueError("La aplicación debe usar el rol técnico servicedesk_app, nunca postgres")
    try:
        password = Path(os.environ.get("DB_PASSWORD_FILE", str(PASSWORD_FILE))).read_text().rstrip("\r\n")
    except OSError:
        raise ValueError("No se puede leer el secreto de aplicación") from None
    if not password or "\n" in password or "\r" in password:
        raise ValueError("El secreto debe contener una única línea no vacía")
    return URL.create(
        "postgresql+psycopg", username=user, password=password,
        host=os.environ.get("DB_HOST", "db"), port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "servicedesk"),
    )


def make_engine():
    return create_engine(database_url(), echo=False, hide_parameters=True,
                         connect_args={"connect_timeout": 5, "options": "-c timezone=UTC"})
