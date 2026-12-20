"""测试用最小业务记录构造辅助函数。"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from crowdlens_server.database.models import (
    Camera,
    CameraCalibration,
    CaptureBatch,
    CaptureSession,
    DetectionResult,
    Photo,
    Scene,
)

TEST_TIME = datetime(2026, 12, 16, 9, 0, 0, 125000, tzinfo=timezone.utc)
VALID_SHA256 = "a" * 64
VALID_CONFIG_HASH = "b" * 64
SAMPLE_BOXES = [
    {"x1": 10.0, "y1": 20.0, "x2": 30.0, "y2": 80.0, "confidence": 0.9}
]


# 创建测试场景记录
def create_scene(session, scene_id: str = "SCENE_ETH", **overrides) -> Scene:
    values = {
        "name": "测试场景",
        "description": "测试用场景",
        "world_origin_x_m": 0.0,
        "world_origin_y_m": 0.0,
        "coordinate_unit": "m",
        "width_m": 12.0,
        "height_m": 36.0,
        "alarm_threshold": 30,
    }
    values.update(overrides)
    scene = Scene(scene_id=scene_id, **values)
    session.add(scene)
    session.flush()
    return scene


# 创建测试逻辑相机记录
def create_camera(
    session, camera_id: str = "CAM_002", scene_id: str = "SCENE_ETH", **overrides
) -> Camera:
    values = {"name": "Camera 2 · c2", "enabled": True}
    values.update(overrides)
    camera = Camera(camera_id=camera_id, scene_id=scene_id, **values)
    session.add(camera)
    session.flush()
    return camera


# 创建测试标定记录
def create_calibration(
    session,
    calibration_id: str = "CAL_CAM_002_V1",
    camera_id: str = "CAM_002",
    version: int = 1,
    **overrides,
) -> CameraCalibration:
    values = {
        "image_width": 1920,
        "image_height": 1080,
        "intrinsic_matrix": [
            [1700.0, 0.0, 960.0],
            [0.0, 1700.0, 540.0],
            [0.0, 0.0, 1.0],
        ],
        "distortion_coeffs": [0.0, 0.0, 0.0, 0.0, 0.0],
        "rotation_matrix": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        "translation_vector": [0.0, 0.0, 0.0],
        "homography_matrix": None,
        "source": "TEST",
        "source_file": "test.xml",
        "coordinate_unit": "cm",
        "world_coordinate_note": "测试坐标说明",
        "distortion_note": "测试畸变说明",
        "preprocessing_note": "测试预处理说明",
        "is_active": False,
    }
    values.update(overrides)
    calibration = CameraCalibration(
        calibration_id=calibration_id,
        camera_id=camera_id,
        version=version,
        **values,
    )
    session.add(calibration)
    session.flush()
    return calibration


# 创建测试采集会话记录
def create_session(
    session,
    session_id: str = "SESSION_001",
    scene_id: str = "SCENE_ETH",
    expected_camera_ids: list[str] | None = None,
    **overrides,
) -> CaptureSession:
    values = {
        "name": "测试采集会话",
        "source": "simulation",
        "expected_camera_ids": (
            ["CAM_002", "CAM_005"]
            if expected_camera_ids is None
            else expected_camera_ids
        ),
        "capture_interval_ms": 1000,
        "status": "active",
        "started_at": TEST_TIME,
        "ended_at": None,
    }
    values.update(overrides)
    capture_session = CaptureSession(scene_id=scene_id, session_id=session_id, **values)
    session.add(capture_session)
    session.flush()
    return capture_session


# 创建测试同步批次记录
def create_batch(
    session,
    session_id: str = "SESSION_001",
    batch_id: str = "BATCH_00000000",
    sequence: int = 0,
    **overrides,
) -> CaptureBatch:
    values = {
        "expected_camera_ids": None,
        "scheduled_at": None,
        "status": "pending",
        "completed_at": None,
    }
    values.update(overrides)
    batch = CaptureBatch(
        session_id=session_id,
        batch_id=batch_id,
        sequence=sequence,
        **values,
    )
    session.add(batch)
    session.flush()
    return batch


# 创建测试原始图片元数据记录
def create_photo(
    session,
    capture_id: str = "550e8400-e29b-41d4-a716-446655440000",
    session_id: str = "SESSION_001",
    batch_id: str = "BATCH_00000000",
    camera_id: str = "CAM_002",
    calibration_id: str | None = None,
    **overrides,
) -> Photo:
    values = {
        "captured_at": TEST_TIME,
        "sent_at": TEST_TIME,
        "received_at": TEST_TIME,
        "source_frame_id": "00000000",
        "source_timestamp": None,
        "width": 1920,
        "height": 1080,
        "format": "jpeg",
        "object_key": f"raw/SCENE_ETH/{session_id}/{camera_id}/{capture_id}.jpg",
        "size_bytes": 123456,
        "sha256": VALID_SHA256,
        "schema_version": "1.0",
    }
    values.update(overrides)
    photo = Photo(
        capture_id=capture_id,
        session_id=session_id,
        batch_id=batch_id,
        camera_id=camera_id,
        calibration_id=calibration_id,
        **values,
    )
    session.add(photo)
    session.flush()
    return photo


# 创建测试检测结果记录
def create_detection_result(
    session,
    detection_id: str = "650e8400-e29b-41d4-a716-446655440000",
    capture_id: str = "550e8400-e29b-41d4-a716-446655440000",
    **overrides,
) -> DetectionResult:
    values = {
        "model_version": "yolov8n-test",
        "config_hash": VALID_CONFIG_HASH,
        "inference_config": {"confidence": 0.25, "iou": 0.45},
        "boxes": SAMPLE_BOXES,
        "person_count": 1,
        "inference_ms": 12.5,
    }
    values.update(overrides)
    result = DetectionResult(
        detection_id=detection_id,
        capture_id=capture_id,
        **values,
    )
    session.add(result)
    session.flush()
    return result


# 创建满足外键依赖的基础场景、相机、会话与批次
def seed_base_records(session) -> None:
    create_scene(session)
    create_camera(session, "CAM_002")
    create_camera(session, "CAM_005", name="Camera 5 · c5")
    create_session(session)
    create_batch(session)


# 构造指向测试数据库的 Alembic 配置
def create_alembic_config(database_url: str) -> Config:
    alembic_config = Config(str(SERVER_ROOT / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(SERVER_ROOT / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    return alembic_config


# 将测试数据库升级到最新迁移版本
def upgrade_database(database_url: str) -> None:
    command.upgrade(create_alembic_config(database_url), "head")
