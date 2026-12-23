"""接口测试公共夹具与上传包构造函数。"""

from __future__ import annotations

import io
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from fake_storage import FakeDetectionEngine, MemoryObjectStorage
from support import SERVER_ROOT, upgrade_database

from database.base import (
    create_database_engine,
    create_database_session_factory,
)
from main import create_app
from service.detection_service import DetectionService
from service.mqtt_publisher import MqttPublisher


# 在测试中固定接口相关环境变量
@pytest.fixture
def api_client(database_url: str):
    upgrade_database(database_url)
    engine = create_database_engine(database_url)
    session_factory = create_database_session_factory(engine)
    storage = MemoryObjectStorage()
    fake_engine = FakeDetectionEngine()
    detection_service = DetectionService(session_factory, storage, engine=fake_engine)
    app = create_app(
        database_url=database_url,
        storage=storage,
        detection_service=detection_service,
        mqtt_publisher=MqttPublisher(False, "127.0.0.1", 1883),
        auto_fusion=False,
    )
    with TestClient(app) as client:
        yield client, storage, fake_engine, session_factory
    engine.dispose()


# 创建测试用 JPEG 字节内容
def create_jpeg_bytes(width: int = 64, height: int = 48, color=(120, 80, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


# 构造合法的 CapturePacket V1 字典
def create_capture_packet(
    camera_id: str = "CAM_001",
    session_id: str = "SESSION_API",
    scene_id: str = "SCENE_API",
    batch_id: str = "BATCH_0001",
    sequence: int = 1,
    capture_id: str | None = None,
    width: int = 64,
    height: int = 48,
    calibration_id: str | None = None,
) -> dict:
    now_text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {
        "schema_version": "1.0",
        "capture_id": capture_id or str(uuid.uuid4()),
        "session_id": session_id,
        "scene_id": scene_id,
        "device_id": "EDGE_001",
        "camera_id": camera_id,
        "batch_id": batch_id,
        "sequence": sequence,
        "source": "simulation",
        "calibration_id": calibration_id,
        "captured_at": now_text,
        "sent_at": now_text,
        "source_frame_id": "00000001",
        "source_timestamp": None,
        "image": {"width": width, "height": height, "format": "jpeg"},
    }


# 通过接口准备场景、相机与会话基础数据
def seed_api_base_data(client: TestClient) -> None:
    response = client.post(
        "/api/v1/scenes",
        json={
            "scene_id": "SCENE_API",
            "name": "接口测试场景",
            "width_m": 12.0,
            "height_m": 36.0,
            "alarm_threshold": 20,
        },
    )
    assert response.status_code == 201, response.text
    for camera_id in ("CAM_001", "CAM_002", "CAM_003"):
        response = client.post(
            "/api/v1/cameras",
            json={"camera_id": camera_id, "scene_id": "SCENE_API", "name": camera_id},
        )
        assert response.status_code == 201, response.text
    response = client.post(
        "/api/v1/sessions",
        json={
            "session_id": "SESSION_API",
            "scene_id": "SCENE_API",
            "name": "接口测试会话",
            "source": "simulation",
            "expected_camera_ids": ["CAM_001", "CAM_002", "CAM_003"],
            "capture_interval_ms": 1000,
        },
    )
    assert response.status_code == 201, response.text


# 通过接口上传一张图片与对应元数据
def upload_capture(client: TestClient, image_bytes: bytes, packet: dict):
    return client.post(
        "/api/v1/captures",
        files={"image": ("frame.jpg", image_bytes, "image/jpeg")},
        data={"metadata": json.dumps(packet, ensure_ascii=False)},
    )
