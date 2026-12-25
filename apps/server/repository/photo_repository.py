"""图片元数据表数据访问。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from database.models import CaptureSession, Photo


# 按 capture_id 查询图片记录
def find_photo(session: Session, capture_id: str) -> Photo | None:
    return session.get(Photo, capture_id)


# 查询指定批次内某相机的图片记录
def find_batch_camera_photo(
    session: Session, session_id: str, batch_id: str, camera_id: str
) -> Photo | None:
    statement = select(Photo).where(
        Photo.session_id == session_id,
        Photo.batch_id == batch_id,
        Photo.camera_id == camera_id,
    )
    return session.scalar(statement)


# 查询同步批次内全部图片记录
def list_batch_photos(
    session: Session, session_id: str, batch_id: str
) -> list[Photo]:
    statement = (
        select(Photo)
        .where(Photo.session_id == session_id, Photo.batch_id == batch_id)
        .order_by(Photo.camera_id)
    )
    return list(session.scalars(statement).all())


# 按过滤条件分页查询图片记录
def list_photos(
    session: Session,
    scene_id: str | None = None,
    camera_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Photo], int]:
    statement = select(Photo)
    count_statement = select(func.count()).select_from(Photo)

    # 按场景过滤时需要先关联会话表取得所属场景
    if scene_id:
        statement = statement.join(
            CaptureSession, Photo.session_id == CaptureSession.session_id
        ).where(CaptureSession.scene_id == scene_id)
        count_statement = count_statement.join(
            CaptureSession, Photo.session_id == CaptureSession.session_id
        ).where(CaptureSession.scene_id == scene_id)
    if camera_id:
        statement = statement.where(Photo.camera_id == camera_id)
        count_statement = count_statement.where(Photo.camera_id == camera_id)
    if session_id:
        statement = statement.where(Photo.session_id == session_id)
        count_statement = count_statement.where(Photo.session_id == session_id)
    if batch_id:
        statement = statement.where(Photo.batch_id == batch_id)
        count_statement = count_statement.where(Photo.batch_id == batch_id)
    if started_at:
        statement = statement.where(Photo.captured_at >= started_at)
        count_statement = count_statement.where(Photo.captured_at >= started_at)
    if ended_at:
        statement = statement.where(Photo.captured_at <= ended_at)
        count_statement = count_statement.where(Photo.captured_at <= ended_at)

    total = int(session.scalar(count_statement) or 0)
    statement = (
        statement.order_by(Photo.captured_at.desc(), Photo.capture_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement).all()), total


# 查询会话下全部图片记录
def list_photos_by_session(session: Session, session_id: str) -> list[Photo]:
    statement = select(Photo).where(Photo.session_id == session_id)
    return list(session.scalars(statement).all())


# 删除会话下全部图片记录
def delete_photos_by_session(session: Session, session_id: str) -> int:
    statement = (
        delete(Photo)
        .where(Photo.session_id == session_id)
        .execution_options(synchronize_session=False)
    )
    result = session.execute(statement)
    return int(result.rowcount or 0)
