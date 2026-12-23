"""批次多视角融合、任务调度与结果持久化业务。"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from crowdlens_fusion import algorithm_version, fuse
from crowdlens_fusion.errors import FusionError
from crowdlens_fusion.models import (
    BoxObservation,
    CalibrationModel,
    CameraConfig,
    CameraObservation,
    FusionOptions,
    RegionConfig,
    SceneConfig,
)
from database.models import Alarm, FusionResult
from repository import (
    alarm_repository,
    batch_repository,
    calibration_repository,
    camera_repository,
    detection_repository,
    fusion_repository,
    photo_repository,
    scene_repository,
    session_repository,
)
from service import event_bus as event_bus_module
from service import mqtt_publisher as mqtt_publisher_module
from service.errors import ServiceError, create_not_found_error
from service.presenters import serialize_alarm, serialize_fusion_result
from service.task_queue import TaskQueue
from time_utils import format_utc_time, get_utc_now

LOGGER = logging.getLogger("server.fusion")


# 计算融合输入配置摘要，用于相同输入复用结果
def create_fusion_config_hash(
    scene_config: SceneConfig,
    camera_configs: list[CameraConfig],
    observations: list[CameraObservation],
    options: FusionOptions,
    detection_descriptors: list[dict[str, Any]],
) -> str:
    canonical = {
        "algorithm_version": algorithm_version,
        "scene": {
            "scene_id": scene_config.scene_id,
            "origin_x_m": scene_config.origin_x_m,
            "origin_y_m": scene_config.origin_y_m,
            "width_m": scene_config.width_m,
            "height_m": scene_config.height_m,
            "grid_resolution_m": scene_config.grid_resolution_m,
            "regions": [
                {
                    "region_id": region.region_id,
                    "name": region.name,
                    "polygon_m": [list(point) for point in region.polygon_m],
                }
                for region in scene_config.regions
            ],
        },
        "cameras": sorted(
            [
                {
                    "camera_id": camera_config.camera_id,
                    "calibration_id": (
                        camera_config.calibration.calibration_id
                        if camera_config.calibration is not None
                        else None
                    ),
                }
                for camera_config in camera_configs
            ],
            key=lambda item: item["camera_id"],
        ),
        "observations": sorted(
            [
                {
                    "camera_id": observation.camera_id,
                    "capture_id": observation.capture_id,
                    "calibration_id": observation.calibration_id,
                    "image_width": observation.image_width,
                    "image_height": observation.image_height,
                    "box_count": len(observation.boxes),
                }
                for observation in observations
            ],
            key=lambda item: item["camera_id"],
        ),
        "detections": sorted(
            detection_descriptors, key=lambda item: item["camera_id"]
        ),
        "options": {
            "match_distance_m": options.match_distance_m,
            "min_confidence": options.min_confidence,
            "gaussian_sigma_m": options.gaussian_sigma_m,
            "grid_resolution_m": options.grid_resolution_m,
        },
    }
    serialized = json.dumps(canonical, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# 管理批次融合任务的提交、执行、告警与通知
class FusionService:
    def __init__(
        self,
        session_factory: sessionmaker,
        detection_service=None,
        mqtt_publisher: mqtt_publisher_module.MqttPublisher | None = None,
        event_bus: event_bus_module.EventBus | None = None,
        task_queue: TaskQueue | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.detection_service = detection_service
        self.mqtt_publisher = mqtt_publisher
        self.event_bus = event_bus
        self.task_queue = task_queue or TaskQueue()

    # 提交批次融合后台任务
    def submit_batch_fusion(
        self, session_id: str, batch_id: str, force: bool = False
    ) -> dict[str, Any]:
        with self.session_factory() as session:
            if batch_repository.find_batch(session, session_id, batch_id) is None:
                raise create_not_found_error("同步批次", f"{session_id}/{batch_id}")
        dedupe_key = f"fusion:{session_id}:{batch_id}:{int(force)}"
        return self.task_queue.submit_task(
            "batch_fusion",
            dedupe_key,
            lambda: self.fuse_batch(session_id, batch_id, force=force),
        )

    # 批次完整后按配置自动提交融合任务
    def trigger_batch_fusion_if_complete(self, session_id: str, batch_id: str) -> dict | None:
        with self.session_factory() as session:
            capture_batch = batch_repository.find_batch(session, session_id, batch_id)
            if capture_batch is None:
                return None
            capture_session = session_repository.find_session(session, session_id)
            if capture_session is None:
                return None
            expected_camera_ids = list(
                capture_batch.expected_camera_ids
                if capture_batch.expected_camera_ids is not None
                else capture_session.expected_camera_ids or []
            )
            photos = photo_repository.list_batch_photos(session, session_id, batch_id)
            received_camera_ids = {photo.camera_id for photo in photos}
            is_complete = len(expected_camera_ids) > 0 and all(
                camera_id in received_camera_ids for camera_id in expected_camera_ids
            )
        if not is_complete:
            return None
        try:
            return self.submit_batch_fusion(session_id, batch_id)
        except ServiceError as error:
            LOGGER.warning(
                "批次自动融合提交失败 session_id=%s batch_id=%s error=%s",
                session_id,
                batch_id,
                error.message,
            )
            return None

    # 查询融合任务状态
    def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self.task_queue.get_task(task_id)

    # 执行单个批次的融合并保存结果与告警
    def fuse_batch(self, session_id: str, batch_id: str, force: bool = False) -> dict[str, Any]:
        # 读取批次图片、已有检测结果与待补检测列表
        with self.session_factory() as session:
            capture_batch = batch_repository.find_batch(session, session_id, batch_id)
            if capture_batch is None:
                raise create_not_found_error("同步批次", f"{session_id}/{batch_id}")
            capture_session = session_repository.find_session(session, session_id)
            if capture_session is None:
                raise create_not_found_error("采集会话", session_id)
            scene = scene_repository.find_scene(session, capture_session.scene_id)
            if scene is None:
                raise create_not_found_error("场景", capture_session.scene_id)
            photos = photo_repository.list_batch_photos(session, session_id, batch_id)
            if not photos:
                raise ServiceError(422, "empty_batch", f"批次没有可融合图片: {session_id}/{batch_id}")

            photo_records: list[dict[str, Any]] = []
            detection_payloads: dict[str, dict[str, Any]] = {}
            missing_detection_capture_ids: list[str] = []
            for photo in photos:
                photo_records.append(
                    {
                        "capture_id": photo.capture_id,
                        "camera_id": photo.camera_id,
                        "calibration_id": photo.calibration_id,
                        "width": photo.width,
                        "height": photo.height,
                    }
                )
                detection_row = detection_repository.find_latest_detection_for_capture(
                    session, photo.capture_id
                )
                if detection_row is None:
                    missing_detection_capture_ids.append(photo.capture_id)
                else:
                    detection_payloads[photo.capture_id] = {
                        "boxes": detection_row.boxes,
                        "model_version": detection_row.model_version,
                        "config_hash": detection_row.config_hash,
                    }

            camera_ids = sorted({record["camera_id"] for record in photo_records})
            camera_records: dict[str, dict[str, Any]] = {}
            calibration_records: dict[str, dict[str, Any]] = {}
            for camera_id in camera_ids:
                camera = camera_repository.find_camera(session, camera_id)
                if camera is None:
                    continue
                camera_records[camera_id] = {
                    "camera_id": camera.camera_id,
                    "install_position": camera.install_position,
                    "pose": camera.pose,
                    "fov_deg": camera.fov_deg,
                }
                calibration_id = next(
                    (
                        record["calibration_id"]
                        for record in photo_records
                        if record["camera_id"] == camera_id
                    ),
                    None,
                )
                if calibration_id is None:
                    continue
                calibration = calibration_repository.find_calibration(session, calibration_id)
                if calibration is not None and calibration.camera_id == camera_id:
                    calibration_records[calibration_id] = {
                        "calibration_id": calibration.calibration_id,
                        "camera_id": calibration.camera_id,
                        "image_width": calibration.image_width,
                        "image_height": calibration.image_height,
                        "intrinsic_matrix": calibration.intrinsic_matrix,
                        "distortion_coeffs": calibration.distortion_coeffs,
                        "rotation_matrix": calibration.rotation_matrix,
                        "translation_vector": calibration.translation_vector,
                        "homography_matrix": calibration.homography_matrix,
                        "coordinate_unit": calibration.coordinate_unit,
                    }
            scene_record = {
                "scene_id": scene.scene_id,
                "world_origin_x_m": scene.world_origin_x_m,
                "world_origin_y_m": scene.world_origin_y_m,
                "width_m": scene.width_m,
                "height_m": scene.height_m,
                "grid_resolution_m": scene.grid_resolution_m,
                "regions": scene.regions or [],
                "alarm_threshold": scene.alarm_threshold,
            }

        # 缺失检测结果的图片按服务层固定配置补做单图检测
        for capture_id in missing_detection_capture_ids:
            if self.detection_service is None:
                raise ServiceError(
                    422,
                    "detection_missing",
                    f"图片尚无检测结果且检测服务未启用: {capture_id}",
                )
            detected = self.detection_service.detect_capture(capture_id)
            detection_payloads[capture_id] = {
                "boxes": detected["boxes"],
                "model_version": detected["model_version"],
                "config_hash": detected["config_hash"],
            }

        # 转换融合输入并生成配置摘要
        scene_config = SceneConfig(
            scene_id=scene_record["scene_id"],
            origin_x_m=scene_record["world_origin_x_m"],
            origin_y_m=scene_record["world_origin_y_m"],
            width_m=scene_record["width_m"],
            height_m=scene_record["height_m"],
            grid_resolution_m=scene_record["grid_resolution_m"],
            regions=[
                RegionConfig(
                    region_id=region["region_id"],
                    name=region.get("name", ""),
                    polygon_m=[
                        (float(point[0]), float(point[1]))
                        for point in region["polygon"]
                    ],
                )
                for region in scene_record["regions"]
            ],
        )
        camera_configs: list[CameraConfig] = []
        observations: list[CameraObservation] = []
        detection_descriptors: list[dict[str, Any]] = []
        for record in sorted(photo_records, key=lambda item: item["camera_id"]):
            camera_record = camera_records.get(record["camera_id"])
            calibration_record = calibration_records.get(record["calibration_id"])
            calibration_model = None
            if calibration_record is not None:
                calibration_model = CalibrationModel(
                    image_width=calibration_record["image_width"],
                    image_height=calibration_record["image_height"],
                    intrinsic_matrix=calibration_record["intrinsic_matrix"],
                    distortion_coeffs=calibration_record["distortion_coeffs"],
                    rotation_matrix=calibration_record["rotation_matrix"],
                    translation_vector=calibration_record["translation_vector"],
                    homography_matrix=calibration_record["homography_matrix"],
                    coordinate_unit=calibration_record["coordinate_unit"],
                    calibration_id=calibration_record["calibration_id"],
                )
            position = (
                tuple(float(value) for value in camera_record["install_position"])
                if camera_record and camera_record["install_position"]
                else None
            )
            pose = None
            if camera_record and camera_record["pose"]:
                pose = (
                    camera_record["pose"].get("yaw_deg"),
                    camera_record["pose"].get("pitch_deg"),
                    camera_record["pose"].get("roll_deg"),
                )
            camera_configs.append(
                CameraConfig(
                    camera_id=record["camera_id"],
                    calibration=calibration_model,
                    position_m=position,
                    pose_deg=pose,
                    fov_deg=camera_record["fov_deg"] if camera_record else None,
                )
            )
            detection = detection_payloads[record["capture_id"]]
            detection_descriptors.append(
                {
                    "camera_id": record["camera_id"],
                    "capture_id": record["capture_id"],
                    "model_version": detection["model_version"],
                    "config_hash": detection["config_hash"],
                }
            )
            observations.append(
                CameraObservation(
                    camera_id=record["camera_id"],
                    capture_id=record["capture_id"],
                    calibration_id=record["calibration_id"],
                    image_width=record["width"],
                    image_height=record["height"],
                    boxes=[
                        BoxObservation(
                            x1=float(box["x1"]),
                            y1=float(box["y1"]),
                            x2=float(box["x2"]),
                            y2=float(box["y2"]),
                            confidence=float(box["confidence"]),
                        )
                        for box in detection["boxes"]
                    ],
                )
            )
        options = FusionOptions()
        config_hash = create_fusion_config_hash(
            scene_config,
            camera_configs,
            observations,
            options,
            detection_descriptors,
        )

        # 相同输入且未强制重算时复用已有融合结果
        with self.session_factory() as session:
            existing = fusion_repository.find_fusion_result_by_batch_config(
                session, session_id, batch_id, algorithm_version, config_hash
            )
            if existing is not None and not force:
                existing_alarm = alarm_repository.find_alarm_by_fusion(
                    session, existing.fusion_id
                )
                return {
                    "fusion": serialize_fusion_result(existing),
                    "alarm": serialize_alarm(existing_alarm) if existing_alarm else None,
                    "reused": True,
                }

        # 调用独立的 N 视角融合引擎
        started_at = time.perf_counter()
        try:
            result = fuse(scene_config, camera_configs, observations, options)
        except (FusionError, ValueError) as error:
            raise ServiceError(422, "fusion_failed", f"多视角融合失败: {error}") from error
        fusion_elapsed_ms = (time.perf_counter() - started_at) * 1000.0
        result_payload = result.to_dict()
        result_metadata = dict(result_payload.get("metadata") or {})
        result_metadata["server_fusion_ms"] = round(fusion_elapsed_ms, 2)
        LOGGER.info(
            "批次融合完成 session_id=%s batch_id=%s person_count=%d cameras=%s duration_ms=%.1f",
            session_id,
            batch_id,
            result_payload["person_count"],
            ",".join(result_metadata.get("valid_camera_ids", [])),
            fusion_elapsed_ms,
        )

        # 持久化融合结果并在强制重算时覆盖同一配置记录
        alarm_payload = None
        with self.session_factory() as session:
            fusion_row = fusion_repository.find_fusion_result_by_batch_config(
                session, session_id, batch_id, result.algorithm_version, config_hash
            )
            if fusion_row is not None and not force:
                existing_alarm = alarm_repository.find_alarm_by_fusion(
                    session, fusion_row.fusion_id
                )
                return {
                    "fusion": serialize_fusion_result(fusion_row),
                    "alarm": serialize_alarm(existing_alarm) if existing_alarm else None,
                    "reused": True,
                }
            if fusion_row is None:
                fusion_row = FusionResult(
                    fusion_id=str(uuid.uuid4()),
                    scene_id=scene_record["scene_id"],
                    session_id=session_id,
                    batch_id=batch_id,
                    algorithm_version=result.algorithm_version,
                    config_hash=config_hash,
                    options=options_payload(options),
                    person_count=int(result_payload["person_count"]),
                    fused_positions=result_payload["fused_positions"],
                    density_grid=result_payload["density_grid"],
                    coverage_mask=result_payload["coverage_mask"],
                    region_stats=result_payload["region_stats"],
                    result_metadata=result_metadata,
                    created_at=get_utc_now(),
                )
                session.add(fusion_row)
            else:
                fusion_row.options = options_payload(options)
                fusion_row.person_count = int(result_payload["person_count"])
                fusion_row.fused_positions = result_payload["fused_positions"]
                fusion_row.density_grid = result_payload["density_grid"]
                fusion_row.coverage_mask = result_payload["coverage_mask"]
                fusion_row.region_stats = result_payload["region_stats"]
                fusion_row.result_metadata = result_metadata
                fusion_row.created_at = get_utc_now()

            # 按场景阈值生成或更新与该融合结果关联的告警
            alarm_row = alarm_repository.find_alarm_by_fusion(session, fusion_row.fusion_id)
            threshold = scene_record["alarm_threshold"]
            exceeds_threshold = (
                threshold is not None and fusion_row.person_count > int(threshold)
            )
            if exceeds_threshold:
                threshold_value = int(threshold)
                level = (
                    "critical"
                    if threshold_value > 0
                    and fusion_row.person_count >= threshold_value * 1.5
                    else "warning"
                )
                message = (
                    f"场景 {scene_record['scene_id']} 批次 {batch_id} "
                    f"融合人数 {fusion_row.person_count} 超过阈值 {threshold_value}"
                )
                if alarm_row is None:
                    alarm_row = Alarm(
                        alarm_id=str(uuid.uuid4()),
                        scene_id=scene_record["scene_id"],
                        session_id=session_id,
                        batch_id=batch_id,
                        fusion_id=fusion_row.fusion_id,
                        threshold=threshold_value,
                        person_count=fusion_row.person_count,
                        level=level,
                        message=message,
                        status="active",
                        created_at=get_utc_now(),
                    )
                    session.add(alarm_row)
                else:
                    alarm_row.threshold = threshold_value
                    alarm_row.person_count = fusion_row.person_count
                    alarm_row.level = level
                    alarm_row.message = message
            try:
                session.flush()
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise ServiceError(
                    409, "fusion_conflict", f"保存融合结果冲突: {error.orig}"
                ) from error
            fusion_payload = serialize_fusion_result(fusion_row)
            if alarm_row is not None:
                alarm_payload = serialize_alarm(alarm_row)
            fusion_event = {
                "fusion_id": fusion_row.fusion_id,
                "scene_id": fusion_row.scene_id,
                "session_id": fusion_row.session_id,
                "batch_id": fusion_row.batch_id,
                "person_count": fusion_row.person_count,
                "alarm_id": alarm_row.alarm_id if alarm_row is not None else None,
                "created_at": format_utc_time(fusion_row.created_at),
            }

        # 向 MQTT 与实时事件通道发布融合与告警轻量通知
        if self.mqtt_publisher is not None:
            self.mqtt_publisher.publish_event(
                f"scenes/{fusion_event['scene_id']}/fusion", fusion_event
            )
            if alarm_payload is not None:
                self.mqtt_publisher.publish_event(
                    f"scenes/{alarm_payload['scene_id']}/alarms", alarm_payload
                )
        if self.event_bus is not None:
            self.event_bus.publish({"type": "fusion_created", "payload": fusion_event})
            if alarm_payload is not None:
                self.event_bus.publish({"type": "alarm_created", "payload": alarm_payload})
        return {"fusion": fusion_payload, "alarm": alarm_payload, "reused": False}

    # 关闭融合服务关联的任务线程池
    def close(self) -> None:
        self.task_queue.close()


# 将融合选项转换为可写入数据库的字典
def options_payload(options: FusionOptions) -> dict[str, Any]:
    return {
        "match_distance_m": options.match_distance_m,
        "min_confidence": options.min_confidence,
        "gaussian_sigma_m": options.gaussian_sigma_m,
        "grid_resolution_m": options.grid_resolution_m,
    }


# 查询融合结果列表
def list_fusion_results(
    session: Session,
    scene_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    rows, total = fusion_repository.list_fusion_results(
        session,
        scene_id=scene_id,
        session_id=session_id,
        batch_id=batch_id,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [serialize_fusion_result(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# 查询单个融合结果
def get_fusion_result(session: Session, fusion_id: str) -> dict[str, Any]:
    row = fusion_repository.find_fusion_result(session, fusion_id)
    if row is None:
        raise create_not_found_error("融合结果", fusion_id)
    return serialize_fusion_result(row)
