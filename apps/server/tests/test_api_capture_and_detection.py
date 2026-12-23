"""图片上传、查询、批次完整性与单图检测接口测试。"""

from __future__ import annotations

import hashlib
import json
import uuid

from api_support import (  # noqa: F401
    api_client,
    create_capture_packet,
    create_jpeg_bytes,
    seed_api_base_data,
)
from fake_storage import FakeDetectionEngine, MemoryObjectStorage
from fastapi.testclient import TestClient
from support import upgrade_database

from database.base import (
    create_database_engine,
    create_database_session_factory,
)
from main import create_app
from service.mqtt_publisher import MqttPublisher
from service.detection_service import DetectionService


# 通过接口上传一张图片与对应元数据
def upload_capture(client: TestClient, image_bytes: bytes, packet: dict):
    return client.post(
        "/api/v1/captures",
        files={"image": ("frame.jpg", image_bytes, "image/jpeg")},
        data={"metadata": json.dumps(packet, ensure_ascii=False)},
    )


# 为指定相机创建测试标定记录
def create_test_calibration(client: TestClient, camera_id: str, calibration_id: str):
    response = client.post(
        f"/api/v1/cameras/{camera_id}/calibrations",
        json={
            "calibration_id": calibration_id,
            "image_width": 64,
            "image_height": 48,
            "intrinsic_matrix": [[60.0, 0.0, 32.0], [0.0, 60.0, 24.0], [0.0, 0.0, 1.0]],
            "distortion_coeffs": [0.0, 0.0, 0.0, 0.0, 0.0],
            "rotation_matrix": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            "translation_vector": [0.0, 0.0, 0.0],
            "source": "TEST",
            "source_file": "test.xml",
            "coordinate_unit": "m",
            "world_coordinate_note": "测试坐标",
            "distortion_note": "无畸变",
            "preprocessing_note": "无预处理",
            "is_active": True,
        },
    )
    assert response.status_code == 201, response.text


# 验证三视角同批次上传、自动检测、查询与批次完整性
def test_capture_upload_detection_and_batch_completeness(api_client):
    client, storage, fake_engine, _ = api_client
    seed_api_base_data(client)
    create_test_calibration(client, "CAM_001", "CAL_CAM_001_V1")

    image_bytes = create_jpeg_bytes(64, 48)
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    first_packet = create_capture_packet(
        camera_id="CAM_001", calibration_id="CAL_CAM_001_V1"
    )
    first_response = upload_capture(client, image_bytes, first_packet)
    assert first_response.status_code == 200, first_response.text
    first_body = first_response.json()
    assert first_body["accepted"] is True
    assert first_body["duplicate"] is False
    assert first_body["sha256"] == image_sha256
    assert first_body["detection_status"] == "ok"
    assert first_body["detection"]["person_count"] == 1
    assert fake_engine.detect_calls == 1

    capture_id = first_packet["capture_id"]
    detail_response = client.get(f"/api/v1/captures/{capture_id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["object_key"] == (
        f"raw/SCENE_API/SESSION_API/CAM_001/{capture_id}.jpg"
    )
    assert detail["sha256"] == image_sha256
    assert detail["image"] == {"width": 64, "height": 48, "format": "jpeg"}
    assert storage.objects[detail["object_key"]] == image_bytes

    image_response = client.get(f"/api/v1/captures/{capture_id}/image")
    assert image_response.status_code == 200
    assert image_response.content == image_bytes
    presigned_response = client.get(
        f"/api/v1/captures/{capture_id}/image", params={"presigned": True}
    )
    assert presigned_response.status_code == 200
    assert "minio.test" in presigned_response.json()["url"]

    # 重复上传相同内容幂等返回，并复用同模型同配置检测结果
    duplicate_response = upload_capture(client, image_bytes, first_packet)
    assert duplicate_response.status_code == 200
    assert duplicate_response.json()["duplicate"] is True
    assert duplicate_response.json()["detection"]["reused"] is True
    assert fake_engine.detect_calls == 1

    # 显式再次触发检测同样复用已有结果
    trigger_response = client.post(f"/api/v1/captures/{capture_id}/detections")
    assert trigger_response.status_code == 200
    assert trigger_response.json()["reused"] is True
    assert fake_engine.detect_calls == 1

    detections_response = client.get(f"/api/v1/captures/{capture_id}/detections")
    assert detections_response.status_code == 200
    detections = detections_response.json()
    assert len(detections) == 1
    config_hash = detections[0]["config_hash"]
    filtered_response = client.get(
        "/api/v1/detections", params={"model_version": fake_engine.model_version}
    )
    assert filtered_response.status_code == 200
    assert filtered_response.json()["total"] == 1
    hash_filtered = client.get("/api/v1/detections", params={"config_hash": config_hash})
    assert hash_filtered.json()["total"] == 1

    # 补齐同批次其余两个视角后批次变为 complete
    for camera_id in ("CAM_002", "CAM_003"):
        packet = create_capture_packet(camera_id=camera_id)
        response = upload_capture(client, image_bytes, packet)
        assert response.status_code == 200, response.text
    batch_response = client.get("/api/v1/sessions/SESSION_API/batches/BATCH_0001")
    assert batch_response.status_code == 200
    batch = batch_response.json()
    assert batch["complete"] is True
    assert batch["status"] == "complete"
    assert batch["missing_camera_ids"] == []
    assert len(batch["photos"]) == 3
    assert fake_engine.detect_calls == 3

    batch_list = client.get("/api/v1/sessions/SESSION_API/batches").json()
    assert len(batch_list) == 1
    assert batch_list[0]["complete"] is True

    # 被历史图片引用的标定不允许删除
    delete_calibration = client.delete("/api/v1/calibrations/CAL_CAM_001_V1")
    assert delete_calibration.status_code == 409
    assert delete_calibration.json()["code"] == "conflict"


# 验证重复冲突、批次视角冲突与输入校验
def test_capture_conflicts_and_validation(api_client):
    client, _, fake_engine, _ = api_client
    seed_api_base_data(client)
    image_bytes = create_jpeg_bytes(64, 48)
    packet = create_capture_packet(camera_id="CAM_001")
    assert upload_capture(client, image_bytes, packet).status_code == 200

    # 相同 capture_id 但图片内容不同返回 409
    different_image = create_jpeg_bytes(64, 48, color=(10, 200, 30))
    conflict_response = upload_capture(client, different_image, packet)
    assert conflict_response.status_code == 409
    assert conflict_response.json()["code"] == "capture_conflict"

    # 同批次同视角出现不同 capture_id 返回 409
    another_packet = create_capture_packet(camera_id="CAM_001")
    batch_conflict = upload_capture(client, image_bytes, another_packet)
    assert batch_conflict.status_code == 409
    assert batch_conflict.json()["code"] == "batch_camera_conflict"

    # 批次序列号与已有批次不一致时拒绝
    sequence_conflict_packet = create_capture_packet(
        camera_id="CAM_002", batch_id="BATCH_0001", sequence=99
    )
    sequence_conflict = upload_capture(client, image_bytes, sequence_conflict_packet)
    assert sequence_conflict.status_code == 409

    # 元数据尺寸与图片实际尺寸不一致返回 422
    wrong_size_packet = create_capture_packet(
        camera_id="CAM_002", batch_id="BATCH_0002", sequence=2, width=128, height=96
    )
    wrong_size = upload_capture(client, image_bytes, wrong_size_packet)
    assert wrong_size.status_code == 422
    assert wrong_size.json()["code"] == "image_metadata_mismatch"

    # 非法元数据 JSON 与缺少字段返回 422
    bad_json = client.post(
        "/api/v1/captures",
        files={"image": ("frame.jpg", image_bytes, "image/jpeg")},
        data={"metadata": "{bad json"},
    )
    assert bad_json.status_code == 422
    assert bad_json.json()["code"] == "invalid_metadata"
    incomplete_packet = create_capture_packet(camera_id="CAM_002")
    incomplete_packet.pop("scene_id")
    incomplete = upload_capture(client, image_bytes, incomplete_packet)
    assert incomplete.status_code == 422
    assert incomplete.json()["code"] == "invalid_metadata"

    # 不存在的场景与不匹配相机归属返回 422
    unknown_scene_packet = create_capture_packet(
        camera_id="CAM_002", batch_id="BATCH_0003", sequence=3, scene_id="SCENE_NONE"
    )
    unknown_scene = upload_capture(client, image_bytes, unknown_scene_packet)
    assert unknown_scene.status_code == 422
    assert unknown_scene.json()["code"] == "scene_not_found"

    # 会话不存在时自动创建单视角会话与批次
    auto_packet = create_capture_packet(
        camera_id="CAM_002",
        session_id="SESSION_AUTO",
        batch_id="BATCH_AUTO",
        sequence=5,
    )
    auto_response = upload_capture(client, image_bytes, auto_packet)
    assert auto_response.status_code == 200, auto_response.text
    auto_session = client.get("/api/v1/sessions/SESSION_AUTO").json()
    assert auto_session["expected_camera_ids"] == ["CAM_002"]
    auto_batch = client.get(
        "/api/v1/sessions/SESSION_AUTO/batches/BATCH_AUTO"
    ).json()
    assert auto_batch["complete"] is True

    # 分页与按相机过滤查询
    list_response = client.get(
        "/api/v1/captures", params={"camera_id": "CAM_001", "page": 1, "page_size": 10}
    )
    assert list_response.status_code == 200
    assert list_response.json()["total"] == 1
    assert fake_engine.detect_calls == 2


# 验证对象存储写入失败时不落库并返回 503
def test_storage_failure_does_not_persist_photo(api_client):
    client, storage, _, _ = api_client
    seed_api_base_data(client)
    storage.fail_upload = True
    packet = create_capture_packet(camera_id="CAM_001")
    response = upload_capture(client, create_jpeg_bytes(64, 48), packet)
    assert response.status_code == 503
    assert response.json()["code"] == "storage_unavailable"
    assert client.get(f"/api/v1/captures/{packet['capture_id']}").status_code == 404


# 验证检测失败时保留已接收原图并返回明确失败
def test_detection_failure_keeps_persisted_photo(database_url: str):
    upgrade_database(database_url)
    engine = create_database_engine(database_url)
    session_factory = create_database_session_factory(engine)
    storage = MemoryObjectStorage()
    failing_engine = FakeDetectionEngine(fail=True)
    detection_service = DetectionService(session_factory, storage, engine=failing_engine)
    app = create_app(
        database_url=database_url,
        storage=storage,
        detection_service=detection_service,
        mqtt_publisher=MqttPublisher(False, "127.0.0.1", 1883),
        auto_fusion=False,
    )
    with TestClient(app) as client:
        seed_api_base_data(client)
        packet = create_capture_packet(camera_id="CAM_001")
        response = upload_capture(client, create_jpeg_bytes(64, 48), packet)
        assert response.status_code == 200
        assert response.json()["accepted"] is True
        assert response.json()["detection_status"] == "failed"
        capture_id = packet["capture_id"]
        assert client.get(f"/api/v1/captures/{capture_id}").status_code == 200
        detection_response = client.post(f"/api/v1/captures/{capture_id}/detections")
        assert detection_response.status_code == 500
        assert detection_response.json()["code"] == "detection_failed"
        assert client.get(f"/api/v1/captures/{capture_id}/detections").json() == []
    engine.dispose()
