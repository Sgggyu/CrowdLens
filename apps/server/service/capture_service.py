"""原图上传接收、MinIO 与 SQLite 持久化业务。"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from database.models import CaptureBatch, CaptureSession, Photo, Scene
from repository import (
    batch_repository,
    calibration_repository,
    camera_repository,
    photo_repository,
    session_repository,
)
from service import capture_validation
from service.errors import (
    ServiceError,
    create_conflict_error,
)
from service.presenters import serialize_photo
from storage.base import ObjectStorage, ObjectStorageError
from time_utils import format_utc_time, get_utc_now

LOGGER = logging.getLogger("server.capture")


# 生成原图对象存储 Key
def build_object_key(scene_id: str, session_id: str, camera_id: str, capture_id: str) -> str:
    return f"raw/{scene_id}/{session_id}/{camera_id}/{capture_id}.jpg"


# 校验元数据中的场景、相机、标定引用并解析或创建会话与批次
def resolve_upload_context(session: Session, packet: dict) -> tuple[CaptureSession, CaptureBatch]:
    scene_id = packet["scene_id"]
    camera_id = packet["camera_id"]
    session_id = packet["session_id"]
    batch_id = packet["batch_id"]

    # 校验场景与逻辑相机存在且归属一致
    if session.get(Scene, scene_id) is None:
        raise ServiceError(422, "scene_not_found", f"场景不存在: {scene_id}")
    camera = camera_repository.find_camera(session, camera_id)
    if camera is None:
        raise ServiceError(422, "camera_not_found", f"逻辑相机不存在: {camera_id}")
    if camera.scene_id != scene_id:
        raise ServiceError(
            422,
            "camera_scene_mismatch",
            f"相机 {camera_id} 不属于场景 {scene_id}",
        )

    # 校验可选标定引用归属于该逻辑相机
    calibration_id = packet.get("calibration_id")
    if calibration_id is not None:
        calibration = calibration_repository.find_calibration(session, calibration_id)
        if calibration is None:
            raise ServiceError(422, "calibration_not_found", f"标定不存在: {calibration_id}")
        if calibration.camera_id != camera_id:
            raise ServiceError(
                422,
                "calibration_camera_mismatch",
                f"标定 {calibration_id} 不属于相机 {camera_id}",
            )

    # 查询或按兼容性策略创建采集会话
    capture_session = session_repository.find_session(session, session_id)
    if capture_session is None:
        capture_session = CaptureSession(
            session_id=session_id,
            scene_id=scene_id,
            name=session_id,
            source=packet["source"],
            expected_camera_ids=[camera_id],
            capture_interval_ms=None,
            status="active",
            started_at=get_utc_now(),
            ended_at=None,
        )
        session.add(capture_session)
        session.flush()
    else:
        if capture_session.scene_id != scene_id:
            raise create_conflict_error(
                f"会话 {session_id} 属于场景 {capture_session.scene_id}，与上报场景不一致"
            )
        if capture_session.source != packet["source"]:
            raise create_conflict_error(
                f"会话 {session_id} 的采集来源为 {capture_session.source}，与上报来源不一致"
            )
        expected_cameras = list(capture_session.expected_camera_ids or [])
        if camera_id not in expected_cameras:
            raise create_conflict_error(
                f"相机 {camera_id} 不在会话 {session_id} 的预期视角列表中"
            )

    # 查询或创建同步批次，并校验序列号一致
    capture_batch = batch_repository.find_batch(session, session_id, batch_id)
    if capture_batch is None:
        capture_batch = CaptureBatch(
            session_id=session_id,
            batch_id=batch_id,
            sequence=packet["sequence"],
            expected_camera_ids=None,
            scheduled_at=None,
            status="pending",
            completed_at=None,
        )
        session.add(capture_batch)
        session.flush()
    else:
        if capture_batch.sequence != packet["sequence"]:
            raise create_conflict_error(
                f"批次 {batch_id} 已存在且 sequence 不一致: "
                f"{capture_batch.sequence} != {packet['sequence']}"
            )
        batch_expected = capture_batch.expected_camera_ids
        if batch_expected is not None and camera_id not in batch_expected:
            raise create_conflict_error(
                f"相机 {camera_id} 不在批次 {batch_id} 的预期视角列表中"
            )
    return capture_session, capture_batch


# 计算批次在当前图片写入后的完整性状态
def update_batch_completion_status(
    session: Session, capture_session: CaptureSession, capture_batch: CaptureBatch
) -> None:
    expected_camera_ids = capture_batch.expected_camera_ids or capture_session.expected_camera_ids
    batch_photos = photo_repository.list_batch_photos(
        session, capture_batch.session_id, capture_batch.batch_id
    )
    received_camera_ids = {photo.camera_id for photo in batch_photos}
    all_received = len(expected_camera_ids) > 0 and all(
        camera_id in received_camera_ids for camera_id in expected_camera_ids
    )
    if all_received:
        capture_batch.status = "complete"
        if capture_batch.completed_at is None:
            capture_batch.completed_at = get_utc_now()
    else:
        capture_batch.status = "pending"
        capture_batch.completed_at = None


# 将已校验原图写入 MinIO 并将元数据写入 SQLite
def persist_capture(
    session: Session,
    storage: ObjectStorage,
    packet: dict,
    validated_upload: capture_validation.ValidatedUpload,
) -> dict:
    # 校验图片实际尺寸与上报元数据一致
    packet_image = packet["image"]
    if packet_image != {
        "width": validated_upload.width,
        "height": validated_upload.height,
        "format": validated_upload.format,
    }:
        raise ServiceError(
            422,
            "image_metadata_mismatch",
            "metadata.image 尺寸或格式与实际 JPEG 不一致",
        )

    # 已存在相同 capture_id 时执行基本幂等或冲突判断
    existing_photo = photo_repository.find_photo(session, packet["capture_id"])
    if existing_photo is not None:
        same_content = (
            existing_photo.sha256 == validated_upload.sha256
            and existing_photo.session_id == packet["session_id"]
            and existing_photo.batch_id == packet["batch_id"]
            and existing_photo.camera_id == packet["camera_id"]
            and existing_photo.calibration_id == packet.get("calibration_id")
        )
        if same_content:
            return {
                "capture_id": existing_photo.capture_id,
                "accepted": True,
                "received_at": format_utc_time(existing_photo.received_at),
                "image_bytes": existing_photo.size_bytes,
                "sha256": existing_photo.sha256,
                "duplicate": True,
            }
        raise create_conflict_error(
            f"capture_id {packet['capture_id']} 已存在但图片内容或关键元数据不一致",
            code="capture_conflict",
        )

    # 并发首传可能同时创建同一批次，冲突时回滚后重试解析已有记录
    capture_session = None
    capture_batch = None
    for attempt in range(3):
        try:
            capture_session, capture_batch = resolve_upload_context(session, packet)
            break
        except IntegrityError:
            session.rollback()
            if attempt == 2:
                raise create_conflict_error(
                    f"并发创建会话或批次冲突: {packet['session_id']}/{packet['batch_id']}"
                )
            time.sleep(0.05)

    # 同批次同视角只允许一张有效图片
    same_batch_photo = photo_repository.find_batch_camera_photo(
        session, packet["session_id"], packet["batch_id"], packet["camera_id"]
    )
    if same_batch_photo is not None:
        raise create_conflict_error(
            f"批次 {packet['batch_id']} 中相机 {packet['camera_id']} 已存在图片 "
            f"{same_batch_photo.capture_id}",
            code="batch_camera_conflict",
        )

    # 写入 MinIO 原图对象
    object_key = build_object_key(
        packet["scene_id"],
        packet["session_id"],
        packet["camera_id"],
        packet["capture_id"],
    )
    minio_started_at = time.perf_counter()
    try:
        with validated_upload.temp_path.open("rb") as source_file:
            storage.put_file(
                object_key,
                source_file,
                length=validated_upload.size_bytes,
                content_type="image/jpeg",
            )
    except ObjectStorageError as error:
        raise ServiceError(503, "storage_unavailable", str(error)) from error
    minio_elapsed_ms = (time.perf_counter() - minio_started_at) * 1000.0

    # 写入 SQLite 图片元数据并刷新批次完整性状态
    received_at = get_utc_now()
    photo = Photo(
        capture_id=packet["capture_id"],
        session_id=packet["session_id"],
        batch_id=packet["batch_id"],
        camera_id=packet["camera_id"],
        calibration_id=packet.get("calibration_id"),
        captured_at=capture_validation.parse_packet_time(packet["captured_at"], "captured_at"),
        sent_at=capture_validation.parse_packet_time(packet["sent_at"], "sent_at"),
        received_at=received_at,
        source_frame_id=packet.get("source_frame_id"),
        source_timestamp=(
            capture_validation.parse_packet_time(packet["source_timestamp"], "source_timestamp")
            if packet.get("source_timestamp")
            else None
        ),
        width=validated_upload.width,
        height=validated_upload.height,
        format=validated_upload.format,
        object_key=object_key,
        size_bytes=validated_upload.size_bytes,
        sha256=validated_upload.sha256,
        schema_version=packet["schema_version"],
    )
    db_started_at = time.perf_counter()
    try:
        session.add(photo)
        session.flush()
        update_batch_completion_status(session, capture_session, capture_batch)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        compensate_uploaded_object(storage, object_key)
        raise create_conflict_error(f"写入图片元数据冲突: {error.orig}") from error
    except SQLAlchemyError as error:
        session.rollback()
        compensate_uploaded_object(storage, object_key)
        raise ServiceError(500, "persistence_failed", f"写入图片元数据失败: {error}") from error
    db_elapsed_ms = (time.perf_counter() - db_started_at) * 1000.0

    LOGGER.info(
        "接收图片成功 capture_id=%s camera_id=%s batch_id=%s size=%d sha256=%s minio_ms=%.1f db_ms=%.1f",
        photo.capture_id,
        photo.camera_id,
        photo.batch_id,
        photo.size_bytes,
        photo.sha256,
        minio_elapsed_ms,
        db_elapsed_ms,
    )
    response = serialize_photo(photo)
    return {
        "capture_id": photo.capture_id,
        "accepted": True,
        "received_at": format_utc_time(photo.received_at),
        "image_bytes": photo.size_bytes,
        "sha256": photo.sha256,
        "duplicate": False,
        "photo": response,
    }


# 数据库失败时补偿删除刚写入的对象
def compensate_uploaded_object(storage: ObjectStorage, object_key: str) -> None:
    try:
        storage.delete_object(object_key)
    except Exception as error:  # noqa: BLE001
        LOGGER.warning("补偿删除 MinIO 对象失败 object_key=%s error=%s", object_key, error)
