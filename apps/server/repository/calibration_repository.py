"""相机标定表数据访问。"""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from database.models import CameraCalibration, Photo
from time_utils import get_utc_now


# 按主键查询标定记录
def find_calibration(session: Session, calibration_id: str) -> CameraCalibration | None:
    return session.get(CameraCalibration, calibration_id)


# 按相机查询版本化标定记录
def list_calibrations(
    session: Session, camera_id: str, active_only: bool = False
) -> list[CameraCalibration]:
    statement = (
        select(CameraCalibration)
        .where(CameraCalibration.camera_id == camera_id)
        .order_by(CameraCalibration.version)
    )
    if active_only:
        statement = statement.where(CameraCalibration.is_active.is_(True))
    return list(session.scalars(statement).all())


# 查询相机当前有效标定
def find_active_calibration(
    session: Session, camera_id: str
) -> CameraCalibration | None:
    statement = select(CameraCalibration).where(
        CameraCalibration.camera_id == camera_id,
        CameraCalibration.is_active.is_(True),
    )
    return session.scalar(statement)


# 查询相机同版本标定记录
def find_calibration_by_version(
    session: Session, camera_id: str, version: int
) -> CameraCalibration | None:
    statement = select(CameraCalibration).where(
        CameraCalibration.camera_id == camera_id,
        CameraCalibration.version == version,
    )
    return session.scalar(statement)


# 取消相机当前所有有效标定
def deactivate_camera_calibrations(session: Session, camera_id: str) -> None:
    session.execute(
        update(CameraCalibration)
        .where(CameraCalibration.camera_id == camera_id)
        .values(is_active=False)
    )


# 判断标定是否已被历史图片引用
def count_calibration_references(session: Session, camera_id: str, calibration_id: str) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(Photo)
        .where(
            Photo.camera_id == camera_id,
            Photo.calibration_id == calibration_id,
        )
    )
    return int(count or 0)
