"""Self-test of the DB fixtures on SQLite (0008.102, 0008.105).

Run from standards/testing: python -m pytest tests -q -c tests/pytest.ini
"""

import pytest
from schema import items
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession


async def _count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(items)) or 0)


async def test_commit_in_code_is_visible_inside_the_test(db_session: AsyncSession) -> None:
    await db_session.execute(insert(items).values(name="committed"))
    await db_session.commit()  # releases a SAVEPOINT only
    assert await _count(db_session) == 1


async def test_rows_of_the_previous_test_are_gone(db_session: AsyncSession) -> None:
    assert await _count(db_session) == 0


async def test_rollback_in_code_is_respected(db_session: AsyncSession) -> None:
    await db_session.execute(insert(items).values(name="rolled back"))
    await db_session.rollback()
    assert await _count(db_session) == 0


async def test_database_test_gets_the_db_marker(
    request: pytest.FixtureRequest, db_session: AsyncSession
) -> None:
    assert request.node.get_closest_marker("db") is not None


def test_plain_test_gets_no_db_marker(request: pytest.FixtureRequest) -> None:
    assert request.node.get_closest_marker("db") is None
