"""数据库迁移、DDL 快照与时间存储测试。"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect

from support import SERVER_ROOT, TEST_TIME, create_alembic_config, create_scene

from database.models import Scene
from time_utils import format_utc_time, parse_utc_time

CORE_TABLES = {
    "scene",
    "camera",
    "camera_calibration",
    "capture_session",
    "capture_batch",
    "photo",
    "detection_result",
    "fusion_result",
    "alarm",
}


# 读取 SQLite 架构中的表、索引与触发器名称
def load_schema_annotations(database_path: Path) -> tuple[set[str], set[str], set[str]]:
    connection = sqlite3.connect(database_path)
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
            )
        }
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        }
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        return tables, indexes, triggers
    finally:
        connection.close()


# 读取指定表的全部字段信息
def load_table_columns(database_path: Path, table_name: str) -> list[tuple]:
    connection = sqlite3.connect(database_path)
    try:
        return list(connection.execute(f"PRAGMA table_info({table_name})"))
    finally:
        connection.close()


def test_migration_creates_core_tables_and_indexes(engine):
    table_names = set(inspect(engine).get_table_names())
    assert CORE_TABLES.issubset(table_names)

    with engine.connect() as connection:
        trigger_names = {
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        index_names = {
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'index' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        }
    assert trigger_names == {
        "trg_camera_calibration_guard_referenced_update",
        "trg_photo_check_scene_insert",
        "trg_photo_check_scene_update",
    }
    assert "uq_camera_calibration_active_camera" in index_names
    assert "ix_photo_camera_captured_at" in index_names
    assert "ix_detection_model_config" in index_names


def test_ddl_snapshot_matches_migration(tmp_path):
    ddl_database = tmp_path / "ddl.db"
    connection = sqlite3.connect(ddl_database)
    try:
        connection.executescript(
            (SERVER_ROOT / "database" / "sql" / "schema.sql").read_text(encoding="utf-8")
        )
    finally:
        connection.close()

    migrated_database = tmp_path / "migrated.db"
    upgrade_url = f"sqlite:///{migrated_database}"
    command.upgrade(create_alembic_config(upgrade_url), "head")

    ddl_tables, ddl_indexes, ddl_triggers = load_schema_annotations(ddl_database)
    migrated_tables, migrated_indexes, migrated_triggers = load_schema_annotations(
        migrated_database
    )
    assert ddl_tables == migrated_tables == CORE_TABLES
    assert ddl_indexes == migrated_indexes
    assert ddl_triggers == migrated_triggers

    for table_name in sorted(CORE_TABLES):
        ddl_columns = load_table_columns(ddl_database, table_name)
        migrated_columns = load_table_columns(migrated_database, table_name)
        assert [column[1:6] for column in ddl_columns] == [
            column[1:6] for column in migrated_columns
        ], f"字段差异: {table_name}"


def test_migration_can_downgrade_and_upgrade(database_url):
    alembic_config = create_alembic_config(database_url)
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")

    database_path = Path(database_url.removeprefix("sqlite:///"))
    tables, _, triggers = load_schema_annotations(database_path)
    assert tables == set()
    assert triggers == set()

    command.upgrade(alembic_config, "head")
    tables, _, triggers = load_schema_annotations(database_path)
    assert tables == CORE_TABLES
    assert len(triggers) == 3


def test_sqlite_connection_pragmas_enabled(engine):
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"


def test_time_columns_store_utc_milliseconds(engine, session_factory):
    explicit_time = datetime(2026, 12, 16, 9, 0, 0, 125999, tzinfo=timezone.utc)
    with session_factory() as session:
        scene = create_scene(session, created_at=explicit_time, updated_at=explicit_time)
        session.add(scene)
        session.commit()

    with engine.connect() as connection:
        stored_created_at = connection.exec_driver_sql(
            "SELECT created_at FROM scene WHERE scene_id = 'SCENE_ETH'"
        ).scalar()
    assert stored_created_at == "2026-12-16T09:00:00.125Z"
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", stored_created_at
    )

    with session_factory() as session:
        loaded_scene = session.get(Scene, "SCENE_ETH")
        assert loaded_scene.created_at == explicit_time.replace(microsecond=125000)
        assert loaded_scene.created_at.tzinfo == timezone.utc


def test_utc_time_helpers_validate_input():
    assert format_utc_time(TEST_TIME) == "2026-12-16T09:00:00.125Z"
    assert parse_utc_time("2026-12-16T09:00:00.125Z") == TEST_TIME

    with pytest.raises(ValueError, match="timezone"):
        format_utc_time(datetime(2026, 12, 16, 9, 0, 0, 125000))

    with pytest.raises(ValueError, match="Invalid UTC timestamp"):
        parse_utc_time("2026-12-16 09:00:00")
