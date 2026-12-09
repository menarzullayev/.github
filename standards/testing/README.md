# Database test templates (decisions 0008.102, 0008.105)

| File | Copy to | Gives |
|---|---|---|
| `db_marker.py` | `tests/db_marker.py` | pytest hooks: every test that requests a DB fixture gets the `db` marker; `db` is registered (`--strict-markers` works) |
| `db_fixtures.py` | `tests/db_fixtures.py` | `db_schema` (tables once per session), `db_engine` (NullPool, per test), `db_session` (one connection, one outer transaction, rolled back at the end) |
| `tests/` | not copied | the self-test of both files on SQLite; run it from `standards/testing`: `python -m pytest tests -q -c tests/pytest.ini` |

## Adopting it in a project

1. Copy the two modules into `tests/`.
2. In `tests/conftest.py`, define the two project fixtures and import the rest:

   ```python
   import os
   import pytest
   from sqlalchemy import MetaData

   from db_fixtures import db_engine, db_session, db_schema
   from db_marker import pytest_addoption, pytest_collection_modifyitems, pytest_configure
   from myproject.db import Base

   __all__ = [
       "db_engine",
       "db_schema",
       "db_session",
       "pytest_addoption",
       "pytest_collection_modifyitems",
       "pytest_configure",
   ]


   @pytest.fixture(scope="session")
   def db_url() -> str:
       return os.environ["TEST_DATABASE_URL"]  # the matrix leg's URL


   @pytest.fixture(scope="session")
   def db_metadata() -> MetaData:
       return Base.metadata
   ```

3. Name the fixtures in `pyproject.toml`:

   ```toml
   [tool.pytest.ini_options]
   db_fixtures = ["db_session", "db_engine"]
   ```

4. Use `db_session` in any test that touches the database. The marker is added for you; do not write `@pytest.mark.db` by hand.

## Rules

- Code under test may call `session.commit()`: the session uses a SAVEPOINT, and the outer transaction still
  rolls back at the end of the test. The self-test checks that a committed row is gone in the next test.
- SQLite uses the documented aiosqlite BEGIN workaround (SAVEPOINT does not work with the stock driver handling).
- The CI input `db-matrix-marker: true` (ci-python.yml, with `db-matrix: true`) runs `-m db` on PostgreSQL and
  MySQL and the whole suite on SQLite. With it on, a server leg with no db-marked test exits 5 and fails: keep
  the input off until the repository has db-marked tests.
- Background: SQLAlchemy docs, "Joining a Session into an External Transaction" (`join_transaction_mode="create_savepoint"`), checked against the current docs.
