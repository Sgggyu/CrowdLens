"""单图检测触发与检测结果查询接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_detection_service
from service.detection_service import DetectionService

router = APIRouter(prefix="/api/v1", tags=["单图检测"])


# 触发单图检测（推理参数固定在服务层默认配置，不对外开放覆盖）
@router.post("/captures/{capture_id}/detections", summary="触发单图检测")
def create_capture_detection(
    capture_id: str,
    detection_service: DetectionService = Depends(get_detection_service),
) -> dict:
    return detection_service.detect_capture(capture_id)


# 查询单张图片的检测结果
@router.get("/captures/{capture_id}/detections", summary="查询图片检测结果")
def list_capture_detections(
    capture_id: str,
    model_version: str | None = Query(default=None),
    config_hash: str | None = Query(default=None),
    detection_service: DetectionService = Depends(get_detection_service),
) -> list[dict]:
    return detection_service.list_capture_detections(
        capture_id, model_version=model_version, config_hash=config_hash
    )


# 按模型版本与推理配置筛选检测结果
@router.get("/detections", summary="查询检测结果列表")
def list_detections(
    capture_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
    model_version: str | None = Query(default=None),
    config_hash: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    detection_service: DetectionService = Depends(get_detection_service),
) -> dict:
    return detection_service.list_detections(
        capture_id=capture_id,
        session_id=session_id,
        batch_id=batch_id,
        model_version=model_version,
        config_hash=config_hash,
        page=page,
        page_size=page_size,
    )
