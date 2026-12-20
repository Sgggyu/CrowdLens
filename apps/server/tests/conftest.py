"""Server 数据库测试公共夹具。"""

from __future__ import annotations

from pathlib import Path

import pytest

from support import SERVER_ROOT, upgrade_database

from crowdlens_server.database.base import (
    create_database_engine,
    create_database_session_factory,
)


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'crowdlens_test.db'}"


@pytest.fixture
def engine(database_url: str):
    upgrade_database(database_url)
    database_engine = create_database_engine(database_url)
    yield database_engine
    database_engine.dispose()


@pytest.fixture
def session_factory(engine):
    return create_database_session_factory(engine)


@pytest.fixture
def session(session_factory):
    with session_factory() as database_session:
        yield database_session
