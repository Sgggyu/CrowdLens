"""Alembic 迁移环境。"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import context

SERVER_ROOT = Path(__file__).resolve().parents[2]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from config import get_database_url
from database import models  # noqa: F401  导入全部模型注册元数据
from database.base import Base, create_database_engine

config = context.config
target_metadata = Base.metadata


# 解析本次迁移使用的数据库地址
def get_migration_database_url() -> str:
    configured_url = config.get_main_option("sqlalchemy.url")
    return get_database_url(configured_url or None)


# 使用 URL 执行离线迁移
def run_migrations_offline() -> None:
    database_url = get_migration_database_url()
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# 使用真实连接执行在线迁移
def run_migrations_online() -> None:
    database_url = get_migration_database_url()
    connectable = create_database_engine(database_url)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
