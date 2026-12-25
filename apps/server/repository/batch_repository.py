"""同步批次表数据访问。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from database.models import CaptureBatch


# 按会话与批次号查询同步批次
def find_batch(
    session: Session, session_id: str, batch_id: str
) -> CaptureBatch | None:
    return session.get(CaptureBatch, (session_id, batch_id))


# 按会话查询同步批次列表
def list_batches(session: Session, session_id: str) -> list[CaptureBatch]:
    statement = (
        select(CaptureBatch)
        .where(CaptureBatch.session_id == session_id)
        .order_by(CaptureBatch.sequence, CaptureBatch.batch_id)
    )
    return list(session.scalars(statement).all())


# 删除会话下全部同步批次
def delete_batches_by_session(session: Session, session_id: str) -> int:
    statement = (
        delete(CaptureBatch)
        .where(CaptureBatch.session_id == session_id)
        .execution_options(synchronize_session=False)
    )
    result = session.execute(statement)
    return int(result.rowcount or 0)
