"""单图检测触发、结果持久化与查询业务。"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
import uuid
from pathlib import Path

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from config import get_detection_inference_settings
from database.models import DetectionResult
from repository import detection_repository, photo_repository
from service.errors import ServiceError, create_not_found_error
from service.presenters import serialize_detection
from storage.base import ObjectStorage, ObjectStorageError

LOGGER = logging.getLogger("server.detection")


# 管理检测引擎懒加载、单图推理与检测结果持久化
class DetectionService:
    def __init__(
        self,
        session_factory: sessionmaker,
        storage: ObjectStorage,
        weights_path: Path | None = None,
        engine=None,
    ) -> None:
        self.session_factory = session_factory
        self.storage = storage
        self.weights_path = weights_path
        self._engine = engine
        self._engine_lock = threading.Lock()

    # 懒加载检测引擎，固定使用服务层默认推理配置
    def get_engine(self):
        if self._engine is not None:
            return self._engine
        with self._engine_lock:
            if self._engine is None:
                try:
                    from crowdlens_detection import DetectionEngine
                    from crowdlens_detection.errors import ModelLoadError
                    from crowdlens_detection.models import InferenceConfig
                except ImportError as error:
                    raise ServiceError(
                        503,
                        "detection_unavailable",
                        f"检测引擎依赖未安装: {error}",
                    ) from error
                try:
                    config = InferenceConfig(**get_detection_inference_settings())
                    self._engine = DetectionEngine(
                        model_path=self.weights_path, config=config
                    )
                except (ModelLoadError, ValueError) as error:
                    raise ServiceError(
                        503, "detection_unavailable", f"检测模型不可用: {error}"
                    ) from error
        return self._engine

    # 将原图从 MinIO 读取到临时文件供检测引擎使用
    def download_photo_to_temp_file(self, object_key: str) -> Path:
        file_descriptor, raw_path = tempfile.mkstemp(
            prefix="crowdlens_detect_", suffix=".jpg"
        )
        temp_path = Path(raw_path)
        try:
            with os.fdopen(file_descriptor, "wb") as target_file:
                for chunk in self.storage.get_object_chunks(object_key):
                    target_file.write(chunk)
        except Exception as error:
            temp_path.unlink(missing_ok=True)
            if isinstance(error, ObjectStorageError):
                raise ServiceError(503, "storage_unavailable", str(error)) from error
            raise
        return temp_path

    # 对指定图片执行检测或复用同模型同配置已有结果
    def detect_capture(self, capture_id: str) -> dict:
        engine = self.get_engine()
        model_version = engine.model_version
        inference_config = engine.config.to_dict()
        from crowdlens_detection.models import create_inference_config_hash

        config_hash = create_inference_config_hash(engine.config)

        with self.session_factory() as session:
            photo = photo_repository.find_photo(session, capture_id)
            if photo is None:
                raise create_not_found_error("图片", capture_id)
            existing = detection_repository.find_detection(
                session, capture_id, model_version, config_hash
            )
            if existing is not None:
                result_payload = serialize_detection(existing)
                result_payload["reused"] = True
                return result_payload
            camera_id = photo.camera_id
            object_key = photo.object_key

        temp_path = self.download_photo_to_temp_file(object_key)
        try:
            from crowdlens_detection import DetectionContext

            detection = engine.detect(
                temp_path,
                DetectionContext(capture_id=capture_id, camera_id=camera_id),
            )
        except Exception as error:
            raise ServiceError(
                500, "detection_failed", f"检测执行失败: {error}"
            ) from error
        finally:
            temp_path.unlink(missing_ok=True)

        # 保存检测结果；失败不删除已持久化的原图
        with self.session_factory() as session:
            detection_row = DetectionResult(
                detection_id=str(uuid.uuid4()),
                capture_id=capture_id,
                model_version=detection.model_version,
                config_hash=detection.config_hash,
                inference_config=dict(detection.inference_config),
                boxes=[box.to_dict() for box in detection.boxes],
                person_count=detection.person_count,
                inference_ms=detection.inference_ms,
            )
            session.add(detection_row)
            db_started_at = time.perf_counter()
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                existing = detection_repository.find_detection(
                    session, capture_id, model_version, config_hash
                )
                if existing is not None:
                    result_payload = serialize_detection(existing)
                    result_payload["reused"] = True
                    return result_payload
                raise ServiceError(
                    409, "detection_conflict", f"保存检测结果冲突: {error.orig}"
                ) from error
            except SQLAlchemyError as error:
                session.rollback()
                raise ServiceError(
                    500, "detection_persistence_failed", f"保存检测结果失败: {error}"
                ) from error
            result_payload = serialize_detection(detection_row)
            result_payload["reused"] = False
            detection_db_ms = (time.perf_counter() - db_started_at) * 1000.0
            LOGGER.info(
                "保存检测结果成功 capture_id=%s person_count=%d inference_ms=%.1f db_ms=%.1f",
                capture_id,
                detection_row.person_count,
                detection_row.inference_ms,
                detection_db_ms,
            )
            return result_payload

    # 查询单张图片的检测结果
    def list_capture_detections(
        self,
        capture_id: str,
        model_version: str | None = None,
        config_hash: str | None = None,
    ) -> list[dict]:
        with self.session_factory() as session:
            if photo_repository.find_photo(session, capture_id) is None:
                raise create_not_found_error("图片", capture_id)
            rows = detection_repository.list_detections_for_capture(
                session,
                capture_id,
                model_version=model_version,
                config_hash=config_hash,
            )
            return [serialize_detection(row) for row in rows]

    # 按业务过滤条件分页查询检测结果
    def list_detections(
        self,
        capture_id: str | None = None,
        session_id: str | None = None,
        batch_id: str | None = None,
        model_version: str | None = None,
        config_hash: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        with self.session_factory() as session:
            rows, total = detection_repository.list_detections(
                session,
                capture_id=capture_id,
                session_id=session_id,
                batch_id=batch_id,
                model_version=model_version,
                config_hash=config_hash,
                page=page,
                page_size=page_size,
            )
            return {
                "items": [serialize_detection(row) for row in rows],
                "total": total,
                "page": page,
                "page_size": page_size,
            }
