"""原图上传、查询与原图访问接口。"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.dependencies import (
    get_database_session,
    get_detection_service,
    get_event_bus,
    get_fusion_service,
    get_object_storage,
    is_auto_fusion_enabled,
)
from config import (
    get_auto_detect_enabled,
    get_minio_config,
    get_upload_max_bytes,
    get_upload_max_pixels,
)
from service import capture_query_service, capture_service
from service import capture_validation
from service.detection_service import DetectionService
from service.errors import ServiceError
from service.event_bus import EventBus
from service.fusion_service import FusionService
from storage.base import ObjectStorage, ObjectStorageError

LOGGER = logging.getLogger("server.capture")
router = APIRouter(prefix="/api/v1", tags=["图片采集"])


# 将查询时间统一归一化为 UTC
def normalize_query_time(value: datetime | None, field_name: str) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ServiceError(422, "invalid_timestamp", f"{field_name} 必须带时区")
    return value.astimezone(timezone.utc)


# 接收 Edge 上传的图片与 CapturePacket V1 元数据
@router.post("/captures", summary="上传图片与 CapturePacket V1 元数据")
async def create_capture(
    image: UploadFile = File(..., description="原始 JPEG 图片"),
    metadata: str = Form(..., description="CapturePacket V1 JSON 字符串"),
    database_session: Session = Depends(get_database_session),
    storage: ObjectStorage = Depends(get_object_storage),
    detection_service: DetectionService = Depends(get_detection_service),
    fusion_service: FusionService = Depends(get_fusion_service),
    event_bus: EventBus = Depends(get_event_bus),
    auto_fusion_enabled: bool = Depends(is_auto_fusion_enabled),
) -> dict:
    packet = capture_validation.validate_capture_metadata(metadata)
    validated_upload = await capture_validation.save_upload_to_temp(
        image, get_upload_max_bytes(), get_upload_max_pixels()
    )
    try:
        response = await run_in_threadpool(
            capture_service.persist_capture,
            database_session,
            storage,
            packet,
            validated_upload,
        )
    finally:
        validated_upload.temp_path.unlink(missing_ok=True)

    # 上传成功后按配置触发单图检测，检测失败不影响已接收的原图
    if get_auto_detect_enabled():
        try:
            detection_payload = await run_in_threadpool(
                detection_service.detect_capture, response["capture_id"]
            )
            response["detection_status"] = "ok"
            response["detection"] = detection_payload
        except Exception as error:  # noqa: BLE001
            LOGGER.warning(
                "图片接收成功但自动检测失败 capture_id=%s error=%s",
                response["capture_id"],
                error,
            )
            response["detection_status"] = "failed"
            response["detection_error"] = str(error)
    else:
        response["detection_status"] = "skipped"

    # 发布上传事件并在批次完整时自动提交融合任务
    event_bus.publish(
        {
            "type": "capture_received",
            "payload": {
                "capture_id": response["capture_id"],
                "session_id": packet["session_id"],
                "batch_id": packet["batch_id"],
                "camera_id": packet["camera_id"],
                "received_at": response["received_at"],
                "detection_status": response["detection_status"],
            },
        }
    )
    if auto_fusion_enabled:
        fusion_service.trigger_batch_fusion_if_complete(
            packet["session_id"], packet["batch_id"]
        )
    return response


# 分页查询图片元数据
@router.get("/captures", summary="按条件分页查询图片")
def list_captures(
    scene_id: str | None = Query(default=None),
    camera_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
    start_time: datetime | None = Query(default=None, description="采集时间起点（带时区）"),
    end_time: datetime | None = Query(default=None, description="采集时间终点（带时区）"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    database_session: Session = Depends(get_database_session),
) -> dict:
    return capture_query_service.list_captures(
        database_session,
        scene_id=scene_id,
        camera_id=camera_id,
        session_id=session_id,
        batch_id=batch_id,
        started_at=normalize_query_time(start_time, "start_time"),
        ended_at=normalize_query_time(end_time, "end_time"),
        page=page,
        page_size=page_size,
    )


# 按 capture_id 查询图片元数据
@router.get("/captures/{capture_id}", summary="查询图片元数据")
def get_capture(
    capture_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return capture_query_service.get_capture(database_session, capture_id)


# 读取原图或生成短时效预签名访问地址
@router.get("/captures/{capture_id}/image", summary="获取原图或预签名地址")
def get_capture_image(
    capture_id: str,
    presigned: bool = Query(default=False, description="为 true 时返回预签名 URL"),
    database_session: Session = Depends(get_database_session),
    storage: ObjectStorage = Depends(get_object_storage),
):
    photo = capture_query_service.require_photo(database_session, capture_id)
    if presigned:
        try:
            presign_config = get_minio_config()
            url = storage.create_presigned_url(
                photo.object_key, presign_config.presign_expire_seconds
            )
        except ObjectStorageError as error:
            raise ServiceError(503, "storage_unavailable", str(error)) from error
        return {
            "capture_id": capture_id,
            "url": url,
            "expires_seconds": presign_config.presign_expire_seconds,
        }
    try:
        if not storage.object_exists(photo.object_key):
            raise ServiceError(404, "object_missing", f"MinIO 中缺少原图对象: {photo.object_key}")
    except ObjectStorageError as error:
        raise ServiceError(503, "storage_unavailable", str(error)) from error

    def stream_chunks() -> Iterator[bytes]:
        try:
            yield from storage.get_object_chunks(photo.object_key)
        except ObjectStorageError as error:
            LOGGER.error("读取原图流失败 capture_id=%s error=%s", capture_id, error)

    return StreamingResponse(
        stream_chunks(),
        media_type="image/jpeg",
        headers={"Content-Disposition": f'inline; filename="{capture_id}.jpg"'},
    )
