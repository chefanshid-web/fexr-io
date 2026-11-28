"""
alembic/env.py
--------------
Configures Alembic migration execution with SQLAlchemy 2.0, dynamic DATABASE_URL
from config.settings, and autogenerate support with type comparison.
"""

from logging.config import fileConfig
import sys
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql import functions

# Enable SQLite dialect compatibility for UUID, JSONB, and now()
@compiles(functions.now, "sqlite")
def _sqlite_now(element, compiler, **kw):
    return "CURRENT_TIMESTAMP"

SQLiteTypeCompiler.visit_UUID = lambda self, type_, **kw: "CHAR(36)"
SQLiteTypeCompiler.visit_JSONB = lambda self, type_, **kw: "JSON"

# Ensure root directory is on Python path
sys.path.append(str(Path(__file__).resolve().parents[1]))

from config import settings
from models import Base

# Alembic Config object
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Point Alembic to our SQLAlchemy Declarative Models
target_metadata = Base.metadata

# Dynamically override sqlalchemy.url with the value from settings / .env
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (generates SQL script without DB connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,  # Detects column type changes (e.g. String length, Enum variants)
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connects to DB and executes DDL directly)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,  # Critical for autogenerate column type diffs
            render_as_batch=True,  # Enables batch mode for SQLite table alterations
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

