"""多视角融合、告警、趋势与实时接口测试。"""

from __future__ import annotations

import time

from api_support import (  # noqa: F401
    api_client,
    create_capture_packet,
    create_jpeg_bytes,
    upload_capture,
)
from fastapi.testclient import TestClient

from database.base import create_database_engine, create_database_session_factory
from fake_storage import FakeDetectionEngine, MemoryObjectStorage
from main import create_app
from service.detection_service import DetectionService
from service.mqtt_publisher import MqttPublisher
from support import upgrade_database


# 创建场景、相机、标定与会话测试基础数据
def seed_fusion_base_data(client: TestClient, alarm_threshold: int | None = 1) -> None:
    scene_response = client.post(
        "/api/v1/scenes",
        json={
            "scene_id": "SCENE_FUSION",
            "name": "融合测试场景",
            "world_origin_x_m": 0.0,
            "world_origin_y_m": 0.0,
            "width_m": 6.0,
            "height_m": 4.0,
            "alarm_threshold": alarm_threshold,
            "grid_resolution_m": 0.5,
            "regions": [
                {
                    "region_id": "REGION_LEFT",
                    "name": "左侧区域",
                    "polygon": [[0.0, 0.0], [3.0, 0.0], [3.0, 4.0], [0.0, 4.0]],
                }
            ],
        },
    )
    assert scene_response.status_code == 201, scene_response.text

    # 创建两个逻辑相机与地面单应标定，图像 64×48 像素对应世界 6×4 米
    for camera_id, name in (("CAM_101", "相机 101"), ("CAM_102", "相机 102")):
        response = client.post(
            "/api/v1/cameras",
            json={
                "camera_id": camera_id,
                "scene_id": "SCENE_FUSION",
                "name": name,
                "install_position": [2.0, 0.0, 3.0],
                "pose": {"yaw_deg": 0.0, "pitch_deg": 30.0, "roll_deg": 0.0},
                "fov_deg": 90.0,
                "visible_polygon": [[0.0, 0.0], [6.0, 0.0], [6.0, 4.0], [0.0, 4.0]],
            },
        )
        assert response.status_code == 201, response.text
        calibration_response = client.post(
            f"/api/v1/cameras/{camera_id}/calibrations",
            json={
                "calibration_id": f"CAL_{camera_id}_V1",
                "image_width": 64,
                "image_height": 48,
                "intrinsic_matrix": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                "distortion_coeffs": [0.0, 0.0, 0.0, 0.0, 0.0],
                "rotation_matrix": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                "translation_vector": [0.0, 0.0, 0.0],
                "homography_matrix": [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 1.0]],
                "source": "TEST",
                "source_file": "test.xml",
                "coordinate_unit": "m",
                "world_coordinate_note": "测试世界坐标",
                "distortion_note": "无畸变",
                "preprocessing_note": "无预处理",
                "is_active": True,
            },
        )
        assert calibration_response.status_code == 201, calibration_response.text

    session_response = client.post(
        "/api/v1/sessions",
        json={
            "session_id": "SESSION_FUSION",
            "scene_id": "SCENE_FUSION",
            "name": "融合测试会话",
            "source": "simulation",
            "expected_camera_ids": ["CAM_101", "CAM_102"],
            "capture_interval_ms": 1000,
        },
    )
    assert session_response.status_code == 201, session_response.text


# 上传指定批次的两个视角图片
def upload_batch_images(
    client: TestClient,
    batch_id: str,
    sequence: int,
    calibration_ids: tuple[str | None, str | None] = ("CAL_CAM_101_V1", "CAL_CAM_102_V1"),
) -> None:
    image_bytes = create_jpeg_bytes(64, 48)
    for index, camera_id in enumerate(("CAM_101", "CAM_102")):
        packet = create_capture_packet(
            camera_id=camera_id,
            session_id="SESSION_FUSION",
            scene_id="SCENE_FUSION",
            batch_id=batch_id,
            sequence=sequence,
            calibration_id=calibration_ids[index],
            width=64,
            height=48,
        )
        response = upload_capture(client, image_bytes, packet)
        assert response.status_code == 200, response.text


# 轮询融合任务直到结束
def wait_for_task(client: TestClient, task_id: str) -> dict:
    deadline = time.time() + 10.0
    while time.time() < deadline:
        response = client.get(f"/api/v1/fusion/tasks/{task_id}")
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] in ("succeeded", "failed"):
            return payload
        time.sleep(0.05)
    raise AssertionError("融合任务超时")


# 配置融合测试场景与双相机相同脚点检测框
def create_fusion_app(database_url: str, auto_fusion: bool = False):
    upgrade_database(database_url)
    engine = create_database_engine(database_url)
    session_factory = create_database_session_factory(engine)
    storage = MemoryObjectStorage()
    boxes = {
        "CAM_101": [
            {"x1": 16.0, "y1": 8.0, "x2": 24.0, "y2": 20.0, "confidence": 0.9},
            {"x1": 36.0, "y1": 18.0, "x2": 44.0, "y2": 30.0, "confidence": 0.8},
        ],
        "CAM_102": [
            {"x1": 16.0, "y1": 8.0, "x2": 24.0, "y2": 20.0, "confidence": 0.85},
            {"x1": 56.0, "y1": 28.0, "x2": 62.0, "y2": 38.0, "confidence": 0.75},
        ],
    }
    fake_engine = FakeDetectionEngine(boxes_by_camera=boxes)
    detection_service = DetectionService(session_factory, storage, engine=fake_engine)
    app = create_app(
        database_url=database_url,
        storage=storage,
        detection_service=detection_service,
        mqtt_publisher=MqttPublisher(False, "127.0.0.1", 1883),
        auto_fusion=auto_fusion,
    )
    return app, fake_engine, engine


# 验证显式触发融合、去重、密度积分、区域统计、告警与确认
def test_batch_fusion_result_density_alarm_and_acknowledge(database_url: str):
    app, fake_engine, engine = create_fusion_app(database_url)
    with TestClient(app) as client:
        seed_fusion_base_data(client)

        # 场景与相机的扩展配置可查询并带出当前有效标定
        scene = client.get("/api/v1/scenes/SCENE_FUSION").json()
        assert scene["grid_resolution_m"] == 0.5
        assert scene["regions"][0]["region_id"] == "REGION_LEFT"
        cameras = client.get("/api/v1/cameras", params={"scene_id": "SCENE_FUSION"}).json()
        assert cameras[0]["install_position"] == [2.0, 0.0, 3.0]
        assert cameras[0]["fov_deg"] == 90.0
        assert cameras[0]["active_calibration_id"] == "CAL_CAM_101_V1"

        # 批次视角未齐时不生成融合任务，补齐后显式提交融合任务
        upload_batch_images(client, "BATCH_FUSION_1", 1)

        task_response = client.post(
            "/api/v1/sessions/SESSION_FUSION/batches/BATCH_FUSION_1/fusion"
        )
        assert task_response.status_code == 202, task_response.text
        task_payload = wait_for_task(client, task_response.json()["task_id"])
        assert task_payload["status"] == "succeeded", task_payload
        assert task_payload["result"]["reused"] is False
        fusion_response = task_payload["result"]["fusion"]

        # 两视角相同脚点合并，同一相机相邻人员不合并，共 3 人
        assert fusion_response["person_count"] == 3
        assert len(fusion_response["fused_positions"]) == 3
        camera_sets = {tuple(sorted(item["camera_ids"])) for item in fusion_response["fused_positions"]}
        assert ("CAM_101", "CAM_102") in camera_sets
        assert ("CAM_101",) in camera_sets
        assert ("CAM_102",) in camera_sets

        # 密度网格积分约等于人数
        grid = fusion_response["density_grid"]
        cell_area = grid["cell_size_m"] ** 2
        integral = sum(sum(row) for row in grid["values"]) * cell_area
        assert abs(integral - fusion_response["person_count"]) < 1e-6
        assert grid["unit"] == "person/m^2"
        assert grid["rows"] == 8 and grid["cols"] == 12

        # 区域统计与覆盖掩码
        region_stats = {item["region_id"]: item for item in fusion_response["region_stats"]}
        assert region_stats["REGION_LEFT"]["area_m2"] == 12.0
        assert region_stats["REGION_LEFT"]["person_count"] == 1
        assert len(fusion_response["coverage_mask"]) == 8

        # 融合人数超过阈值触发告警并可确认
        alarms_response = client.get("/api/v1/alarms", params={"scene_id": "SCENE_FUSION"})
        assert alarms_response.status_code == 200
        alarms = alarms_response.json()
        assert alarms["total"] == 1
        alarm = alarms["items"][0]
        assert alarm["fusion_id"] == fusion_response["fusion_id"]
        assert alarm["threshold"] == 1
        assert alarm["person_count"] == 3
        assert alarm["status"] == "active"
        assert alarms["status_counts"]["active"] == 1

        acknowledge = client.post(
            f"/api/v1/alarms/{alarm['alarm_id']}/acknowledge",
            json={"note": "已处理"},
        )
        assert acknowledge.status_code == 200
        assert acknowledge.json()["status"] == "acknowledged"
        assert acknowledge.json()["acknowledge_note"] == "已处理"
        duplicate_ack = client.post(f"/api/v1/alarms/{alarm['alarm_id']}/acknowledge")
        assert duplicate_ack.status_code == 409

        # 相同输入再次融合复用已有结果，不重复建告警
        repeat_response = client.post(
            "/api/v1/sessions/SESSION_FUSION/batches/BATCH_FUSION_1/fusion"
        )
        repeat_task = wait_for_task(client, repeat_response.json()["task_id"])
        assert repeat_task["result"]["reused"] is True
        assert repeat_task["result"]["fusion"]["fusion_id"] == fusion_response["fusion_id"]
        assert client.get("/api/v1/alarms").json()["total"] == 1

        # 列表与详情查询，按场景过滤
        results = client.get("/api/v1/fusion/results", params={"scene_id": "SCENE_FUSION"})
        assert results.status_code == 200
        assert results.json()["total"] == 1
        detail = client.get(f"/api/v1/fusion/results/{fusion_response['fusion_id']}")
        assert detail.status_code == 200
        assert detail.json()["person_count"] == 3
        assert client.get("/api/v1/fusion/results/UNKNOWN").status_code == 404

        # 历史趋势汇总融合人数、单图计数与告警状态
        trends = client.get("/api/v1/analytics/trends", params={"scene_id": "SCENE_FUSION"})
        assert trends.status_code == 200
        trend_payload = trends.json()
        assert trend_payload["summary"]["fused_batch_count"] == 1
        assert trend_payload["summary"]["alarm_count"] == 1
        item = trend_payload["items"][0]
        assert item["batch_id"] == "BATCH_FUSION_1"
        assert item["fused_person_count"] == 3
        assert item["camera_counts"]["CAM_101"] == 2
        assert item["camera_counts"]["CAM_102"] == 2
        assert item["alarm_status"] == "acknowledged"
    engine.dispose()


# 验证批次完整后自动融合与强制重算
def test_auto_fusion_on_complete_batch_and_force_recompute(database_url: str):
    app, _, engine = create_fusion_app(database_url, auto_fusion=True)
    with TestClient(app) as client:
        seed_fusion_base_data(client)
        upload_batch_images(client, "BATCH_AUTO_1", 1)

        # 等待自动融合结果写入
        deadline = time.time() + 10.0
        payload = None
        while time.time() < deadline:
            response = client.get(
                "/api/v1/fusion/results",
                params={"session_id": "SESSION_FUSION", "batch_id": "BATCH_AUTO_1"},
            )
            if response.status_code == 200 and response.json()["total"] > 0:
                payload = response.json()
                break
            time.sleep(0.05)
        assert payload is not None, "自动融合未在超时时间内完成"
        first_fusion_id = payload["items"][0]["fusion_id"]

        # 强制重算生成新融合结果，并关联新告警
        force_task = client.post(
            "/api/v1/sessions/SESSION_FUSION/batches/BATCH_AUTO_1/fusion",
            params={"force": True},
        )
        task_payload = wait_for_task(client, force_task.json()["task_id"])
        assert task_payload["status"] == "succeeded", task_payload
        assert task_payload["result"]["reused"] is False
        assert task_payload["result"]["fusion"]["fusion_id"] == first_fusion_id
        results = client.get(
            "/api/v1/fusion/results",
            params={"session_id": "SESSION_FUSION", "batch_id": "BATCH_AUTO_1"},
        ).json()
        assert results["total"] == 1
        assert client.get("/api/v1/alarms").json()["total"] == 1
    engine.dispose()


# 验证场景/相机配置更新、标定四点求 H 与错误处理
def test_config_updates_and_homography_solver(api_client):
    client, _, _, _ = api_client
    seed_fusion_base_data(client)

    # 更新场景网格分辨率与区域
    patched_scene = client.patch(
        "/api/v1/scenes/SCENE_FUSION",
        json={
            "grid_resolution_m": 1.0,
            "regions": [
                {
                    "region_id": "REGION_TOP",
                    "name": "上方区域",
                    "polygon": [[0.0, 2.0], [6.0, 2.0], [6.0, 4.0], [0.0, 4.0]],
                }
            ],
        },
    )
    assert patched_scene.status_code == 200
    assert patched_scene.json()["grid_resolution_m"] == 1.0
    assert patched_scene.json()["regions"][0]["region_id"] == "REGION_TOP"

    # 更新相机安装姿态与视场，清空可选字段
    patched_camera = client.patch(
        "/api/v1/cameras/CAM_101",
        json={"fov_deg": 60.0, "install_position": [1.0, 1.0, 2.5]},
    )
    assert patched_camera.status_code == 200
    assert patched_camera.json()["install_position"] == [1.0, 1.0, 2.5]
    assert patched_camera.json()["fov_deg"] == 60.0
    invalid_camera = client.patch("/api/v1/cameras/CAM_101", json={"fov_deg": 200.0})
    assert invalid_camera.status_code == 422
    invalid_pose = client.patch(
        "/api/v1/cameras/CAM_101", json={"pose": {"yaw_deg": None}}
    )
    assert invalid_pose.status_code == 422

    # 四点求解单应矩阵：图像像素 = 10 倍世界坐标
    solve_response = client.post(
        "/api/v1/calibrations/solve-homography",
        json={
            "image_points": [[0.0, 0.0], [60.0, 0.0], [60.0, 40.0], [0.0, 40.0]],
            "world_points": [[0.0, 0.0], [6.0, 0.0], [6.0, 4.0], [0.0, 4.0]],
        },
    )
    assert solve_response.status_code == 200, solve_response.text
    matrix = solve_response.json()["homography_matrix"]
    assert abs(matrix[0][0] - 10.0) < 1e-6
    assert abs(matrix[1][1] - 10.0) < 1e-6
    assert abs(matrix[0][2]) < 1e-6

    # 点数不足或共线时返回 422
    bad_points = client.post(
        "/api/v1/calibrations/solve-homography",
        json={"image_points": [[0.0, 0.0]], "world_points": [[0.0, 0.0]]},
    )
    assert bad_points.status_code == 422
    collinear = client.post(
        "/api/v1/calibrations/solve-homography",
        json={
            "image_points": [[0.0, 0.0], [1.0, 1.0], [2.0, 2.0], [3.0, 3.0]],
            "world_points": [[0.0, 0.0], [1.0, 1.0], [2.0, 2.0], [3.0, 3.0]],
        },
    )
    assert collinear.status_code == 422


# 验证批次缺少图片或融合输入无有效标定时返回明确失败
def test_fusion_failure_cases(database_url: str):
    app, _, engine = create_fusion_app(database_url)
    with TestClient(app) as client:
        seed_fusion_base_data(client)

        # 批次不存在返回 404
        missing = client.post("/api/v1/sessions/SESSION_FUSION/batches/NO_SUCH/fusion")
        assert missing.status_code == 404

        # 批次图片均无标定时融合任务失败并给出错误码
        upload_batch_images(client, "BATCH_NO_CAL", 2, calibration_ids=(None, None))
        task_response = client.post(
            "/api/v1/sessions/SESSION_FUSION/batches/BATCH_NO_CAL/fusion"
        )
        assert task_response.status_code == 202
        task_payload = wait_for_task(client, task_response.json()["task_id"])
        assert task_payload["status"] == "failed"
        assert task_payload["error"]["code"] == "fusion_failed"
    engine.dispose()


# 验证清理会话批次会删除关联数据并允许同批次重新上传
def test_clear_session_batches_removes_related_data_and_allows_reupload(database_url: str):
    app, _, engine = create_fusion_app(database_url)
    with TestClient(app) as client:
        seed_fusion_base_data(client)
        upload_batch_images(client, "BATCH_CLEAR_1", 1)
        task_response = client.post(
            "/api/v1/sessions/SESSION_FUSION/batches/BATCH_CLEAR_1/fusion"
        )
        task_payload = wait_for_task(client, task_response.json()["task_id"])
        assert task_payload["status"] == "succeeded", task_payload
        assert client.get("/api/v1/captures", params={"session_id": "SESSION_FUSION"}).json()["total"] == 2
        assert client.get("/api/v1/detections", params={"session_id": "SESSION_FUSION"}).json()["total"] == 2
        assert client.get("/api/v1/fusion/results", params={"session_id": "SESSION_FUSION"}).json()["total"] == 1
        assert client.get("/api/v1/alarms", params={"session_id": "SESSION_FUSION"}).json()["total"] == 1

        # 清理批次后关联业务记录与原图对象都被删除，会话本身保留
        clear_response = client.delete("/api/v1/sessions/SESSION_FUSION/batches")
        assert clear_response.status_code == 200, clear_response.text
        assert clear_response.json() == {
            "session_id": "SESSION_FUSION",
            "deleted_batches": 1,
            "deleted_photos": 2,
            "deleted_detections": 2,
            "deleted_fusion_results": 1,
            "deleted_alarms": 1,
            "deleted_objects": 2,
        }
        assert client.get("/api/v1/sessions/SESSION_FUSION/batches").json() == []
        assert client.get("/api/v1/captures", params={"session_id": "SESSION_FUSION"}).json()["total"] == 0
        assert client.get("/api/v1/detections", params={"session_id": "SESSION_FUSION"}).json()["total"] == 0
        assert client.get("/api/v1/fusion/results", params={"session_id": "SESSION_FUSION"}).json()["total"] == 0
        assert client.get("/api/v1/alarms", params={"session_id": "SESSION_FUSION"}).json()["total"] == 0
        assert client.get("/api/v1/sessions/SESSION_FUSION").status_code == 200
        assert app.state.storage.objects == {}

        empty_clear = client.delete("/api/v1/sessions/SESSION_FUSION/batches")
        assert empty_clear.status_code == 200
        assert empty_clear.json()["deleted_batches"] == 0
        assert empty_clear.json()["deleted_photos"] == 0
        assert client.delete("/api/v1/sessions/SESSION_NONE/batches").status_code == 404

        # 清理后同一批次同一视角可重新上传，不再返回 409
        upload_batch_images(client, "BATCH_CLEAR_1", 1)
        assert client.get("/api/v1/captures", params={"session_id": "SESSION_FUSION"}).json()["total"] == 2
    engine.dispose()
