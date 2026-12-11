"""Alembic environment: ``alembic upgrade head`` with DATABASE_URL set."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import engine_from_config, pool

from shelfsense.api.db import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or os.getenv(
    "DATABASE_URL", "sqlite:///./shelfsense.db"
)
config.set_main_option("sqlalchemy.url", url)
target_metadata = Base.metadata


def run_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
