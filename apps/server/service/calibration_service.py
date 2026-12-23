"""相机标定管理业务。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from crowdlens_fusion.calibration.homography import solve_homography_from_points
from crowdlens_fusion.errors import FusionError
from database.models import CameraCalibration
from repository import calibration_repository
from service.camera_service import require_camera
from service.errors import (
    ServiceError,
    create_bad_request_error,
    create_conflict_error,
    create_not_found_error,
)
from service.presenters import serialize_calibration


# 获取标定记录或抛出 404 异常
def require_calibration(session: Session, calibration_id: str) -> CameraCalibration:
    calibration = calibration_repository.find_calibration(session, calibration_id)
    if calibration is None:
        raise create_not_found_error("标定", calibration_id)
    return calibration


# 列出相机下标定版本
def list_calibrations(
    session: Session, camera_id: str, active_only: bool = False
) -> list[dict]:
    require_camera(session, camera_id)
    calibrations = calibration_repository.list_calibrations(
        session, camera_id, active_only=active_only
    )
    return [serialize_calibration(calibration) for calibration in calibrations]


# 查询单个标定记录
def get_calibration(session: Session, calibration_id: str) -> dict:
    return serialize_calibration(require_calibration(session, calibration_id))


# 计算相机下一个可用标定版本号
def get_next_calibration_version(session: Session, camera_id: str) -> int:
    max_version = session.scalar(
        select(func.max(CameraCalibration.version)).where(
            CameraCalibration.camera_id == camera_id
        )
    )
    return int(max_version or 0) + 1


# 为相机新增版本化标定
def create_calibration(session: Session, camera_id: str, payload: dict) -> dict:
    require_camera(session, camera_id)
    calibration_id = payload["calibration_id"]
    if calibration_repository.find_calibration(session, calibration_id) is not None:
        raise create_conflict_error(f"标定已存在: {calibration_id}")
    version = payload.get("version")
    if version is None:
        version = get_next_calibration_version(session, camera_id)
    if calibration_repository.find_calibration_by_version(session, camera_id, version) is not None:
        raise create_conflict_error(f"相机 {camera_id} 已存在版本 {version} 的标定")

    is_active = bool(payload.get("is_active", False))
    if is_active:
        calibration_repository.deactivate_camera_calibrations(session, camera_id)
    calibration = CameraCalibration(
        calibration_id=calibration_id,
        camera_id=camera_id,
        version=version,
        image_width=payload["image_width"],
        image_height=payload["image_height"],
        intrinsic_matrix=payload["intrinsic_matrix"],
        distortion_coeffs=payload["distortion_coeffs"],
        rotation_matrix=payload["rotation_matrix"],
        translation_vector=payload["translation_vector"],
        homography_matrix=payload.get("homography_matrix"),
        source=payload["source"],
        source_file=payload["source_file"],
        coordinate_unit=payload["coordinate_unit"],
        world_coordinate_note=payload["world_coordinate_note"],
        distortion_note=payload["distortion_note"],
        preprocessing_note=payload["preprocessing_note"],
        is_active=is_active,
    )
    session.add(calibration)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"创建标定冲突: {error.orig}") from error
    return serialize_calibration(calibration)


# 更新标定说明信息（几何参数不可覆盖，需新建版本）
def update_calibration(session: Session, calibration_id: str, updates: dict) -> dict:
    calibration = require_calibration(session, calibration_id)
    allowed_fields = {
        "source",
        "source_file",
        "world_coordinate_note",
        "distortion_note",
        "preprocessing_note",
    }
    changed = False
    for field, value in updates.items():
        if field in allowed_fields:
            setattr(calibration, field, value)
            changed = True
    if not changed:
        raise create_bad_request_error("至少需要提供一个可更新的说明字段")
    session.commit()
    return serialize_calibration(calibration)


# 切换相机唯一有效标定
def activate_calibration(session: Session, calibration_id: str) -> dict:
    calibration = require_calibration(session, calibration_id)
    calibration_repository.deactivate_camera_calibrations(session, calibration.camera_id)
    calibration.is_active = True
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"激活标定冲突: {error.orig}") from error
    return serialize_calibration(calibration)


# 删除未被历史图片引用的标定记录
def delete_calibration(session: Session, calibration_id: str) -> dict:
    calibration = require_calibration(session, calibration_id)
    references = calibration_repository.count_calibration_references(
        session, calibration.camera_id, calibration_id
    )
    if references:
        raise create_conflict_error(f"标定已被 {references} 张历史图片引用，不能删除")
    session.delete(calibration)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error("标定仍被其他业务数据引用，不能删除") from error
    return {"calibration_id": calibration_id, "deleted": True}


# 由图像像素点与对应世界地面点求解单应矩阵
def solve_ground_homography(
    image_points: list[tuple[float, float]], world_points: list[tuple[float, float]]
) -> dict:
    try:
        homography_matrix = solve_homography_from_points(image_points, world_points)
    except FusionError as error:
        raise ServiceError(
            422, "invalid_calibration_points", f"无法求解地面单应矩阵: {error}"
        ) from error
    return {"homography_matrix": homography_matrix}
