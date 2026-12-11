"""Migraciones con la misma identidad no administradora de la aplicación."""
from alembic import context

from app.db import Base, make_engine
from app import models  # noqa: F401: registra el modelo en metadata

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = make_engine()
    try:
        with engine.connect() as connection:
            # public es el esquema predeterminado; Alembic debe normalizarlo a None
            # también para excluir su propia tabla de la comparación de metadata.
            context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
