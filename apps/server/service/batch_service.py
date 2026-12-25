"""同步批次查询、清理与完整性业务。"""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database.models import CaptureBatch
from repository import (
    alarm_repository,
    batch_repository,
    detection_repository,
    fusion_repository,
    photo_repository,
)
from service.errors import ServiceError, create_not_found_error
from service.presenters import serialize_batch, serialize_photo
from service.session_service import require_session
from storage.base import ObjectStorage

LOGGER = logging.getLogger("server.batch")


# 计算批次有效预期视角与已接收视角
def resolve_batch_cameras(
    session: Session, capture_batch: CaptureBatch
) -> tuple[list[str], list[str]]:
    capture_session = require_session(session, capture_batch.session_id)
    expected_camera_ids = list(
        capture_batch.expected_camera_ids
        if capture_batch.expected_camera_ids is not None
        else capture_session.expected_camera_ids or []
    )
    batch_photos = photo_repository.list_batch_photos(
        session, capture_batch.session_id, capture_batch.batch_id
    )
    received_camera_ids = [photo.camera_id for photo in batch_photos]
    return expected_camera_ids, received_camera_ids


# 列出会话下全部同步批次及完整性
def list_batches(session: Session, session_id: str) -> list[dict]:
    require_session(session, session_id)
    batches = batch_repository.list_batches(session, session_id)
    result_items: list[dict] = []
    for capture_batch in batches:
        expected_camera_ids, received_camera_ids = resolve_batch_cameras(session, capture_batch)
        result_items.append(
            serialize_batch(capture_batch, expected_camera_ids, received_camera_ids)
        )
    return result_items


# 查询单个批次详情、图片列表与缺失视角
def get_batch(session: Session, session_id: str, batch_id: str) -> dict:
    require_session(session, session_id)
    capture_batch = batch_repository.find_batch(session, session_id, batch_id)
    if capture_batch is None:
        raise create_not_found_error("同步批次", f"{session_id}/{batch_id}")
    expected_camera_ids, received_camera_ids = resolve_batch_cameras(session, capture_batch)
    batch_payload = serialize_batch(
        capture_batch, expected_camera_ids, received_camera_ids
    )
    photos = photo_repository.list_batch_photos(session, session_id, batch_id)
    batch_payload["photos"] = [serialize_photo(photo) for photo in photos]
    return batch_payload


# 清理会话下全部批次及其图片、检测、融合与告警记录
def clear_session_batches(session: Session, storage: ObjectStorage, session_id: str) -> dict:
    require_session(session, session_id)
    session_photos = photo_repository.list_photos_by_session(session, session_id)
    object_keys = [photo.object_key for photo in session_photos]

    # 按外键依赖顺序删除告警、融合、检测、图片与批次记录
    try:
        deleted_alarms = alarm_repository.delete_alarms_by_session(session, session_id)
        deleted_fusion_results = fusion_repository.delete_fusion_results_by_session(
            session, session_id
        )
        deleted_detections = detection_repository.delete_detections_by_photo_session(
            session, session_id
        )
        deleted_photos = photo_repository.delete_photos_by_session(session, session_id)
        deleted_batches = batch_repository.delete_batches_by_session(session, session_id)
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        raise ServiceError(500, "persistence_failed", f"清理批次失败: {error}") from error

    # 数据库清理成功后删除原图对象，单个对象失败只记录日志
    deleted_objects = 0
    for object_key in object_keys:
        try:
            storage.delete_object(object_key)
            deleted_objects += 1
        except Exception as error:  # noqa: BLE001
            LOGGER.warning(
                "清理批次删除 MinIO 对象失败 object_key=%s error=%s", object_key, error
            )
    return {
        "session_id": session_id,
        "deleted_batches": deleted_batches,
        "deleted_photos": deleted_photos,
        "deleted_detections": deleted_detections,
        "deleted_fusion_results": deleted_fusion_results,
        "deleted_alarms": deleted_alarms,
        "deleted_objects": deleted_objects,
    }
