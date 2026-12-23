"""逻辑相机与标定管理接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.dependencies import get_database_session
from api.schemas.calibration_schemas import (
    CalibrationCreateRequest,
    CalibrationUpdateRequest,
    SolveHomographyRequest,
)
from api.schemas.camera_schemas import (
    CameraCreateRequest,
    CameraUpdateRequest,
)
from service import calibration_service, camera_service

router = APIRouter(prefix="/api/v1", tags=["相机与标定"])


# 列出逻辑相机
@router.get("/cameras", summary="列出逻辑相机")
def list_cameras(
    scene_id: str | None = Query(default=None, description="按场景过滤"),
    database_session: Session = Depends(get_database_session),
) -> list[dict]:
    return camera_service.list_cameras(database_session, scene_id)


# 创建逻辑相机
@router.post("/cameras", status_code=201, summary="创建逻辑相机")
def create_camera(
    request_body: CameraCreateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return camera_service.create_camera(database_session, request_body.model_dump())


# 查询单个逻辑相机
@router.get("/cameras/{camera_id}", summary="查询逻辑相机详情")
def get_camera(
    camera_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return camera_service.get_camera(database_session, camera_id)


# 更新逻辑相机
@router.patch("/cameras/{camera_id}", summary="更新逻辑相机")
def update_camera(
    camera_id: str,
    request_body: CameraUpdateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return camera_service.update_camera(
        database_session, camera_id, request_body.model_dump(exclude_unset=True)
    )


# 删除逻辑相机
@router.delete("/cameras/{camera_id}", summary="删除逻辑相机")
def delete_camera(
    camera_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return camera_service.delete_camera(database_session, camera_id)


# 列出相机标定版本
@router.get("/cameras/{camera_id}/calibrations", summary="列出相机标定版本")
def list_calibrations(
    camera_id: str,
    active_only: bool = Query(default=False, description="只返回当前有效标定"),
    database_session: Session = Depends(get_database_session),
) -> list[dict]:
    return calibration_service.list_calibrations(
        database_session, camera_id, active_only=active_only
    )


# 为相机新增标定版本
@router.post(
    "/cameras/{camera_id}/calibrations", status_code=201, summary="新增相机标定版本"
)
def create_calibration(
    camera_id: str,
    request_body: CalibrationCreateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return calibration_service.create_calibration(
        database_session, camera_id, request_body.model_dump()
    )


# 由四组图像与世界点求解地面单应矩阵
@router.post("/calibrations/solve-homography", summary="由对应点求解地面单应矩阵")
def solve_ground_homography(request_body: SolveHomographyRequest) -> dict:
    return calibration_service.solve_ground_homography(
        request_body.image_points, request_body.world_points
    )


# 查询单个标定
@router.get("/calibrations/{calibration_id}", summary="查询标定详情")
def get_calibration(
    calibration_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return calibration_service.get_calibration(database_session, calibration_id)


# 更新标定说明信息
@router.patch("/calibrations/{calibration_id}", summary="更新标定说明信息")
def update_calibration(
    calibration_id: str,
    request_body: CalibrationUpdateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return calibration_service.update_calibration(
        database_session, calibration_id, request_body.model_dump(exclude_unset=True)
    )


# 激活标定为相机当前有效版本
@router.post("/calibrations/{calibration_id}/activate", summary="激活标定")
def activate_calibration(
    calibration_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return calibration_service.activate_calibration(database_session, calibration_id)


# 删除未被引用的标定
@router.delete("/calibrations/{calibration_id}", summary="删除标定")
def delete_calibration(
    calibration_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return calibration_service.delete_calibration(database_session, calibration_id)
