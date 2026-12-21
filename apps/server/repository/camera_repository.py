"""逻辑相机表数据访问。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import (
    Camera,
    CameraCalibration,
    Photo,
)


# 按主键查询逻辑相机
def find_camera(session: Session, camera_id: str) -> Camera | None:
    return session.get(Camera, camera_id)


# 按场景过滤并列出逻辑相机
def list_cameras(session: Session, scene_id: str | None = None) -> list[Camera]:
    statement = select(Camera).order_by(Camera.scene_id, Camera.camera_id)
    if scene_id:
        statement = statement.where(Camera.scene_id == scene_id)
    return list(session.scalars(statement).all())


# 统计引用相机的标定与图片数量
def count_camera_references(session: Session, camera_id: str) -> tuple[int, int]:
    calibration_count = session.scalar(
        select(func.count())
        .select_from(CameraCalibration)
        .where(CameraCalibration.camera_id == camera_id)
    )
    photo_count = session.scalar(
        select(func.count()).select_from(Photo).where(Photo.camera_id == camera_id)
    )
    return int(calibration_count or 0), int(photo_count or 0)
