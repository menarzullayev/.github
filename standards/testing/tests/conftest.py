"""Self-test wiring: one SQLite file per session; the template modules sit one level up."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from db_fixtures import db_engine, db_schema, db_session
from db_marker import pytest_addoption, pytest_collection_modifyitems, pytest_configure
from schema import metadata

__all__ = [
    "db_engine",
    "db_schema",
    "db_session",
    "pytest_addoption",
    "pytest_collection_modifyitems",
    "pytest_configure",
]


@pytest.fixture(scope="session")
def db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    path: Path = tmp_path_factory.mktemp("db") / "selftest.db"
    return f"sqlite+aiosqlite:///{path}"


@pytest.fixture(scope="session")
def db_metadata() -> sa.MetaData:
    return metadata
