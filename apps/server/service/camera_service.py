"""逻辑相机管理业务。"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models import Camera
from repository import camera_repository
from service.errors import (
    create_conflict_error,
    create_not_found_error,
)
from service.presenters import serialize_camera
from service.scene_service import require_scene
from time_utils import get_utc_now


# 获取逻辑相机或抛出 404 异常
def require_camera(session: Session, camera_id: str) -> Camera:
    camera = camera_repository.find_camera(session, camera_id)
    if camera is None:
        raise create_not_found_error("相机", camera_id)
    return camera


# 按场景过滤列出逻辑相机
def list_cameras(session: Session, scene_id: str | None = None) -> list[dict]:
    if scene_id:
        require_scene(session, scene_id)
    cameras = camera_repository.list_cameras(session, scene_id)
    return [serialize_camera(camera) for camera in cameras]


# 查询单个逻辑相机
def get_camera(session: Session, camera_id: str) -> dict:
    return serialize_camera(require_camera(session, camera_id))


# 创建逻辑相机
def create_camera(session: Session, payload: dict) -> dict:
    require_scene(session, payload["scene_id"])
    if camera_repository.find_camera(session, payload["camera_id"]) is not None:
        raise create_conflict_error(f"相机已存在: {payload['camera_id']}")
    camera = Camera(
        camera_id=payload["camera_id"],
        scene_id=payload["scene_id"],
        name=payload["name"],
        enabled=payload.get("enabled", True),
    )
    session.add(camera)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"创建相机冲突: {error.orig}") from error
    return serialize_camera(camera)


# 更新相机名称或启用状态
def update_camera(session: Session, camera_id: str, updates: dict) -> dict:
    camera = require_camera(session, camera_id)
    for field in ("name", "enabled"):
        if field in updates:
            setattr(camera, field, updates[field])
    camera.updated_at = get_utc_now()
    session.commit()
    return serialize_camera(camera)


# 删除未被引用的逻辑相机
def delete_camera(session: Session, camera_id: str) -> dict:
    camera = require_camera(session, camera_id)
    calibration_count, photo_count = camera_repository.count_camera_references(session, camera_id)
    if calibration_count or photo_count:
        raise create_conflict_error(
            f"相机仍被 {calibration_count} 条标定和 {photo_count} 张图片引用，不能删除"
        )
    session.delete(camera)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error("相机仍被会话或其他业务数据引用，不能删除") from error
    return {"camera_id": camera_id, "deleted": True}
