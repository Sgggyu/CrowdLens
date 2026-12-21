"""采集会话表数据访问。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import CaptureBatch, CaptureSession


# 按主键查询采集会话
def find_session(session: Session, session_id: str) -> CaptureSession | None:
    return session.get(CaptureSession, session_id)


# 按场景过滤并列出采集会话
def list_sessions(session: Session, scene_id: str | None = None) -> list[CaptureSession]:
    statement = select(CaptureSession).order_by(
        CaptureSession.created_at, CaptureSession.session_id
    )
    if scene_id:
        statement = statement.where(CaptureSession.scene_id == scene_id)
    return list(session.scalars(statement).all())


# 判断会话下是否已有同步批次
def session_has_batches(session: Session, session_id: str) -> bool:
    statement = select(CaptureBatch.session_id).where(
        CaptureBatch.session_id == session_id
    ).limit(1)
    return session.scalar(statement) is not None
