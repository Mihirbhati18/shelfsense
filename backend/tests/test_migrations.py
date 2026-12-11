"""The Alembic migration must build exactly the schema the models describe."""

import os
from pathlib import Path

import pytest

pytest.importorskip("alembic")
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import create_engine, inspect  # noqa: E402

from shelfsense.api.db import Base  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture()
def url(tmp_path):
    return os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'migrate.db'}")


def test_upgrade_matches_models_and_downgrade_cleans_up(url):
    config = alembic_config(url)
    command.upgrade(config, "head")
    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names()) - {"alembic_version"}
        assert tables == set(Base.metadata.tables)
        for name, table in Base.metadata.tables.items():
            migrated = {c["name"] for c in inspector.get_columns(name)}
            assert migrated == set(table.columns.keys()), name
        with engine.connect() as connection:
            head = ScriptDirectory.from_config(config).get_current_head()
            assert MigrationContext.configure(connection).get_current_revision() == head
    finally:
        command.downgrade(config, "base")
        remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
        engine.dispose()
    assert remaining == set()
