"""场景表数据访问。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import Camera, CaptureSession, Scene


# 按主键查询场景
def find_scene(session: Session, scene_id: str) -> Scene | None:
    return session.get(Scene, scene_id)


# 按创建顺序列出全部场景
def list_scenes(session: Session) -> list[Scene]:
    statement = select(Scene).order_by(Scene.created_at, Scene.scene_id)
    return list(session.scalars(statement).all())


# 统计场景关联的相机与会话数量
def count_scene_references(session: Session, scene_id: str) -> tuple[int, int]:
    camera_count = session.scalar(
        select(func.count()).select_from(Camera).where(Camera.scene_id == scene_id)
    )
    session_count = session.scalar(
        select(func.count()).select_from(CaptureSession).where(CaptureSession.scene_id == scene_id)
    )
    return int(camera_count or 0), int(session_count or 0)
