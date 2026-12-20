"""SQLite 引擎、会话工厂与 ORM 基类。"""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from crowdlens_server.config import get_database_url


# 声明 ORM 模型基类
class Base(DeclarativeBase):
    pass


# 为每个新建 SQLite 连接启用外键、WAL 与忙等待
def configure_sqlite_connection(dbapi_connection, connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.execute("PRAGMA busy_timeout = 5000")
    cursor.close()


# 创建配置好 SQLite 行为的数据库引擎
def create_database_engine(database_url: str | None = None) -> Engine:
    resolved_url = get_database_url(database_url)
    engine = create_engine(
        resolved_url,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    event.listen(engine, "connect", configure_sqlite_connection)
    return engine


# 创建数据库会话工厂
def create_database_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, expire_on_commit=False)
