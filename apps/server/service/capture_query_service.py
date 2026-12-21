"""图片元数据查询业务。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from database.models import Photo
from repository import photo_repository
from service.errors import create_not_found_error
from service.presenters import serialize_photo


# 获取图片记录或抛出 404 异常
def require_photo(session: Session, capture_id: str) -> Photo:
    photo = photo_repository.find_photo(session, capture_id)
    if photo is None:
        raise create_not_found_error("图片", capture_id)
    return photo


# 查询单张图片元数据
def get_capture(session: Session, capture_id: str) -> dict:
    return serialize_photo(require_photo(session, capture_id))


# 按过滤条件分页查询图片元数据
def list_captures(
    session: Session,
    scene_id: str | None = None,
    camera_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    photos, total = photo_repository.list_photos(
        session,
        scene_id=scene_id,
        camera_id=camera_id,
        session_id=session_id,
        batch_id=batch_id,
        started_at=started_at,
        ended_at=ended_at,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [serialize_photo(photo) for photo in photos],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
