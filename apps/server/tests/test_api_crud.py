"""场景、相机、标定与会话管理接口测试。"""

from __future__ import annotations

from api_support import api_client, seed_api_base_data  # noqa: F401


# 验证场景增删改查及引用保护
def test_scene_crud_and_reference_guard(api_client):
    client, _, _, _ = api_client
    create_response = client.post(
        "/api/v1/scenes",
        json={
            "scene_id": "SCENE_CRUD",
            "name": "CRUD 场景",
            "width_m": 10,
            "height_m": 20,
            "alarm_threshold": 15,
        },
    )
    assert create_response.status_code == 201
    assert create_response.json()["scene_id"] == "SCENE_CRUD"

    duplicate = client.post(
        "/api/v1/scenes",
        json={"scene_id": "SCENE_CRUD", "name": "重复", "width_m": 1, "height_m": 1},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "conflict"

    update_response = client.patch(
        "/api/v1/scenes/SCENE_CRUD",
        json={"name": "更新场景", "alarm_threshold": 25},
    )
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "更新场景"
    assert update_response.json()["alarm_threshold"] == 25

    list_response = client.get("/api/v1/scenes")
    assert list_response.status_code == 200
    assert any(scene["scene_id"] == "SCENE_CRUD" for scene in list_response.json())

    camera_response = client.post(
        "/api/v1/cameras",
        json={"camera_id": "CAM_CRUD", "scene_id": "SCENE_CRUD", "name": "CRUD 相机"},
    )
    assert camera_response.status_code == 201
    delete_conflict = client.delete("/api/v1/scenes/SCENE_CRUD")
    assert delete_conflict.status_code == 409

    client.delete("/api/v1/cameras/CAM_CRUD")
    delete_response = client.delete("/api/v1/scenes/SCENE_CRUD")
    assert delete_response.status_code == 200
    assert delete_response.json()["deleted"] is True
    assert client.get("/api/v1/scenes/SCENE_CRUD").status_code == 404


# 验证相机增删改查与场景校验
def test_camera_crud_and_scene_validation(api_client):
    client, _, _, session_factory = api_client
    seed_api_base_data(client)

    missing_scene = client.post(
        "/api/v1/cameras",
        json={"camera_id": "CAM_BAD", "scene_id": "SCENE_NONE", "name": "无效"},
    )
    assert missing_scene.status_code == 404

    update_response = client.patch(
        "/api/v1/cameras/CAM_001", json={"name": "主视角", "enabled": False}
    )
    assert update_response.status_code == 200
    assert update_response.json()["enabled"] is False

    detail = client.get("/api/v1/cameras/CAM_001")
    assert detail.status_code == 200
    assert detail.json()["name"] == "主视角"

    filtered = client.get("/api/v1/cameras", params={"scene_id": "SCENE_API"})
    assert filtered.status_code == 200
    assert len(filtered.json()) == 3

    delete_response = client.delete("/api/v1/cameras/CAM_003")
    assert delete_response.status_code == 200
    assert client.get("/api/v1/cameras/CAM_003").status_code == 404


# 验证标定版本新增、激活切换与删除保护
def test_calibration_crud_and_activation(api_client):
    client, _, _, _ = api_client
    seed_api_base_data(client)
    payload = {
        "calibration_id": "CAL_CAM_001_V1",
        "image_width": 640,
        "image_height": 480,
        "intrinsic_matrix": [[500.0, 0.0, 320.0], [0.0, 500.0, 240.0], [0.0, 0.0, 1.0]],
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
    }
    first = client.post("/api/v1/cameras/CAM_001/calibrations", json=payload)
    assert first.status_code == 201
    assert first.json()["version"] == 1
    assert first.json()["is_active"] is True

    second_payload = dict(payload)
    second_payload["calibration_id"] = "CAL_CAM_001_V2"
    second_payload["is_active"] = True
    second = client.post("/api/v1/cameras/CAM_001/calibrations", json=second_payload)
    assert second.status_code == 201
    assert second.json()["version"] == 2

    calibrations = client.get("/api/v1/cameras/CAM_001/calibrations").json()
    assert [item["is_active"] for item in calibrations] == [False, True]

    activate_first = client.post("/api/v1/calibrations/CAL_CAM_001_V1/activate")
    assert activate_first.status_code == 200
    assert activate_first.json()["is_active"] is True
    calibrations = client.get("/api/v1/cameras/CAM_001/calibrations").json()
    assert [item["is_active"] for item in calibrations] == [True, False]

    patch_response = client.patch(
        "/api/v1/calibrations/CAL_CAM_001_V1", json={"preprocessing_note": "已更新"}
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["preprocessing_note"] == "已更新"

    delete_response = client.delete("/api/v1/calibrations/CAL_CAM_001_V2")
    assert delete_response.status_code == 200
    assert client.get("/api/v1/calibrations/CAL_CAM_001_V2").status_code == 404


# 验证会话增删改查与批次删除保护
def test_session_crud_and_lifecycle(api_client):
    client, _, _, _ = api_client
    seed_api_base_data(client)

    invalid_camera = client.post(
        "/api/v1/sessions",
        json={
            "session_id": "SESSION_BAD",
            "scene_id": "SCENE_API",
            "name": "无效会话",
            "source": "camera",
            "expected_camera_ids": ["CAM_NONE"],
        },
    )
    assert invalid_camera.status_code == 404

    update_response = client.patch(
        "/api/v1/sessions/SESSION_API",
        json={"status": "ended", "capture_interval_ms": 2000},
    )
    assert update_response.status_code == 200
    assert update_response.json()["status"] == "ended"
    assert update_response.json()["ended_at"] is not None

    resume_response = client.patch(
        "/api/v1/sessions/SESSION_API", json={"status": "active"}
    )
    assert resume_response.status_code == 200
    assert resume_response.json()["ended_at"] is None

    delete_response = client.delete("/api/v1/sessions/SESSION_API")
    assert delete_response.status_code == 200
    assert client.get("/api/v1/sessions/SESSION_API").status_code == 404
