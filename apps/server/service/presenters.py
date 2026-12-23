"""ORM 对象到 API 响应字典的转换。"""

from __future__ import annotations

from datetime import datetime

from database.models import (
    Alarm,
    Camera,
    CameraCalibration,
    CaptureBatch,
    CaptureSession,
    DetectionResult,
    FusionResult,
    Photo,
    Scene,
)
from time_utils import format_utc_time


# 格式化可空 UTC 时间
def format_optional_time(value: datetime | None) -> str | None:
    if value is None:
        return None
    return format_utc_time(value)


# 转换场景记录
def serialize_scene(scene: Scene) -> dict:
    return {
        "scene_id": scene.scene_id,
        "name": scene.name,
        "description": scene.description,
        "world_origin_x_m": scene.world_origin_x_m,
        "world_origin_y_m": scene.world_origin_y_m,
        "coordinate_unit": scene.coordinate_unit,
        "width_m": scene.width_m,
        "height_m": scene.height_m,
        "alarm_threshold": scene.alarm_threshold,
        "grid_resolution_m": scene.grid_resolution_m,
        "regions": list(scene.regions or []),
        "created_at": format_utc_time(scene.created_at),
        "updated_at": format_utc_time(scene.updated_at),
    }


# 转换逻辑相机记录
def serialize_camera(
    camera: Camera, active_calibration_id: str | None = None
) -> dict:
    return {
        "camera_id": camera.camera_id,
        "scene_id": camera.scene_id,
        "name": camera.name,
        "enabled": bool(camera.enabled),
        "install_position": camera.install_position,
        "pose": camera.pose,
        "fov_deg": camera.fov_deg,
        "visible_polygon": camera.visible_polygon,
        "active_calibration_id": active_calibration_id,
        "created_at": format_utc_time(camera.created_at),
        "updated_at": format_utc_time(camera.updated_at),
    }


# 转换标定记录
def serialize_calibration(calibration: CameraCalibration) -> dict:
    return {
        "calibration_id": calibration.calibration_id,
        "camera_id": calibration.camera_id,
        "version": calibration.version,
        "image_width": calibration.image_width,
        "image_height": calibration.image_height,
        "intrinsic_matrix": calibration.intrinsic_matrix,
        "distortion_coeffs": calibration.distortion_coeffs,
        "rotation_matrix": calibration.rotation_matrix,
        "translation_vector": calibration.translation_vector,
        "homography_matrix": calibration.homography_matrix,
        "source": calibration.source,
        "source_file": calibration.source_file,
        "coordinate_unit": calibration.coordinate_unit,
        "world_coordinate_note": calibration.world_coordinate_note,
        "distortion_note": calibration.distortion_note,
        "preprocessing_note": calibration.preprocessing_note,
        "is_active": bool(calibration.is_active),
        "created_at": format_utc_time(calibration.created_at),
    }


# 转换采集会话记录
def serialize_session(capture_session: CaptureSession) -> dict:
    return {
        "session_id": capture_session.session_id,
        "scene_id": capture_session.scene_id,
        "name": capture_session.name,
        "source": capture_session.source,
        "expected_camera_ids": list(capture_session.expected_camera_ids or []),
        "capture_interval_ms": capture_session.capture_interval_ms,
        "status": capture_session.status,
        "started_at": format_optional_time(capture_session.started_at),
        "ended_at": format_optional_time(capture_session.ended_at),
        "created_at": format_utc_time(capture_session.created_at),
    }


# 转换图片元数据记录
def serialize_photo(photo: Photo) -> dict:
    return {
        "capture_id": photo.capture_id,
        "session_id": photo.session_id,
        "batch_id": photo.batch_id,
        "camera_id": photo.camera_id,
        "calibration_id": photo.calibration_id,
        "captured_at": format_utc_time(photo.captured_at),
        "sent_at": format_utc_time(photo.sent_at),
        "received_at": format_utc_time(photo.received_at),
        "source_frame_id": photo.source_frame_id,
        "source_timestamp": format_optional_time(photo.source_timestamp),
        "image": {
            "width": photo.width,
            "height": photo.height,
            "format": photo.format,
        },
        "object_key": photo.object_key,
        "size_bytes": photo.size_bytes,
        "sha256": photo.sha256,
        "schema_version": photo.schema_version,
    }


# 转换单图检测结果记录
def serialize_detection(detection: DetectionResult) -> dict:
    return {
        "detection_id": detection.detection_id,
        "capture_id": detection.capture_id,
        "model_version": detection.model_version,
        "config_hash": detection.config_hash,
        "inference_config": detection.inference_config,
        "boxes": detection.boxes,
        "person_count": detection.person_count,
        "inference_ms": detection.inference_ms,
        "created_at": format_utc_time(detection.created_at),
    }


# 转换同步批次记录及完整性信息
def serialize_batch(
    batch: CaptureBatch,
    expected_camera_ids: list[str],
    received_camera_ids: list[str],
) -> dict:
    missing_camera_ids = [
        camera_id for camera_id in expected_camera_ids if camera_id not in received_camera_ids
    ]
    return {
        "session_id": batch.session_id,
        "batch_id": batch.batch_id,
        "sequence": batch.sequence,
        "expected_camera_ids": list(expected_camera_ids),
        "received_camera_ids": list(received_camera_ids),
        "missing_camera_ids": missing_camera_ids,
        "complete": len(missing_camera_ids) == 0 and len(expected_camera_ids) > 0,
        "status": batch.status,
        "scheduled_at": format_optional_time(batch.scheduled_at),
        "created_at": format_utc_time(batch.created_at),
        "completed_at": format_optional_time(batch.completed_at),
    }


# 转换融合结果记录
def serialize_fusion_result(fusion: FusionResult) -> dict:
    return {
        "fusion_id": fusion.fusion_id,
        "scene_id": fusion.scene_id,
        "session_id": fusion.session_id,
        "batch_id": fusion.batch_id,
        "algorithm_version": fusion.algorithm_version,
        "config_hash": fusion.config_hash,
        "options": fusion.options,
        "person_count": fusion.person_count,
        "fused_positions": fusion.fused_positions,
        "density_grid": fusion.density_grid,
        "coverage_mask": fusion.coverage_mask,
        "region_stats": fusion.region_stats,
        "metadata": fusion.result_metadata,
        "created_at": format_utc_time(fusion.created_at),
    }


# 转换告警记录
def serialize_alarm(alarm: Alarm) -> dict:
    return {
        "alarm_id": alarm.alarm_id,
        "scene_id": alarm.scene_id,
        "session_id": alarm.session_id,
        "batch_id": alarm.batch_id,
        "fusion_id": alarm.fusion_id,
        "threshold": alarm.threshold,
        "person_count": alarm.person_count,
        "level": alarm.level,
        "message": alarm.message,
        "status": alarm.status,
        "created_at": format_utc_time(alarm.created_at),
        "acknowledged_at": format_optional_time(alarm.acknowledged_at),
        "acknowledge_note": alarm.acknowledge_note,
    }
