from io import BytesIO

from PIL import Image

from conftest import create_view_images, create_view_payload


def test_add_delete_views_builds_shared_frame_batches(simulator_client, tmp_path):
    view_a_dir = create_view_images(tmp_path / "view_a", ("00000000", "00000010"))
    view_b_dir = create_view_images(tmp_path / "view_b", ("00000000", "00000010", "00000020"))

    first = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_a_dir, "CAM_100", "EDGE_100"))
    second = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_b_dir, "CAM_200", "EDGE_200"))
    assert first.status_code == 200
    assert second.status_code == 200

    status = simulator_client.get("/api/v1/status").json()
    assert status["dataset"]["ready"] is True
    assert status["dataset"]["batch_count"] == 2
    assert len(status["dataset"]["views"]) == 2

    batch = simulator_client.get("/api/v1/batches/current").json()
    assert batch["frame_id"] == "00000000"
    assert {camera["camera_id"] for camera in batch["cameras"]} == {"CAM_100", "CAM_200"}
    assert all(camera["metadata"]["source_frame_id"] == "00000000" for camera in batch["cameras"])
    assert all(camera["metadata"]["source_timestamp"] is None for camera in batch["cameras"])

    delete_response = simulator_client.delete(f"/api/v1/dataset/views/{first.json()['id']}")
    assert delete_response.status_code == 200
    remaining_batch = simulator_client.get("/api/v1/batches/current").json()
    assert [camera["camera_id"] for camera in remaining_batch["cameras"]] == ["CAM_200"]


def test_update_view_applies_metadata_fields(simulator_client, tmp_path):
    view_dir = create_view_images(tmp_path / "view", ("00000005",))
    created = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir)).json()

    response = simulator_client.put(
        f"/api/v1/dataset/views/{created['id']}",
        json=create_view_payload(
            view_dir,
            session_id="SESSION_CUSTOM",
            scene_id="SCENE_CUSTOM",
            calibration_id="CAL_CUSTOM",
        ),
    )

    assert response.status_code == 200
    metadata = simulator_client.get("/api/v1/batches/current").json()["cameras"][0]["metadata"]
    assert metadata["session_id"] == "SESSION_CUSTOM"
    assert metadata["scene_id"] == "SCENE_CUSTOM"
    assert metadata["calibration_id"] == "CAL_CUSTOM"
    assert metadata["sequence"] == 5


def test_view_validation_rejects_invalid_or_duplicate_entries(simulator_client, tmp_path):
    view_dir = create_view_images(tmp_path / "view", ("00000000",))
    first = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir, "CAM_100", "EDGE_100"))
    assert first.status_code == 200

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    missing_images = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(empty_dir, "CAM_200", "EDGE_200"))
    assert missing_images.status_code == 422

    duplicate_camera = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir, "CAM_100", "EDGE_200"))
    assert duplicate_camera.status_code == 422

    duplicate_device = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir, "CAM_200", "EDGE_100"))
    assert duplicate_device.status_code == 422


def test_device_mapping_updates_next_capture_for_arbitrary_device(simulator_client, tmp_path):
    view_dir = create_view_images(tmp_path / "view", ("00000125",))
    created = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir, "CAM_100", "EDGE_100")).json()

    capture = simulator_client.get("/api/v1/devices/EDGE_100/next-capture")
    assert capture.status_code == 200
    payload = capture.json()
    assert payload["camera_id"] == "CAM_100"
    assert payload["metadata"]["source_frame_id"] == "00000125"
    assert simulator_client.get("/api/v1/devices/EDGE_UNKNOWN/next-capture").status_code == 404

    mapping_response = simulator_client.put(
        "/api/v1/devices/mappings",
        json={"mappings": [{"view_id": created["id"], "device_id": "EDGE_999"}]},
    )
    assert mapping_response.status_code == 200
    assert simulator_client.get("/api/v1/devices/EDGE_100/next-capture").status_code == 404
    assert simulator_client.get("/api/v1/devices/EDGE_999/next-capture").status_code == 200

    image_response = simulator_client.get(payload["image_url"])
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(image_response.content)) as image:
        assert image.size == (16, 12)


def test_device_mapping_rejects_duplicate_device_ids_atomically(simulator_client, tmp_path):
    view_a_dir = create_view_images(tmp_path / "view_a", ("00000000",))
    view_b_dir = create_view_images(tmp_path / "view_b", ("00000000",))
    view_a = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_a_dir, "CAM_100", "EDGE_100")).json()
    view_b = simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_b_dir, "CAM_200", "EDGE_200")).json()

    response = simulator_client.put(
        "/api/v1/devices/mappings",
        json={"mappings": [{"view_id": view_a["id"], "device_id": "EDGE_SAME"}, {"view_id": view_b["id"], "device_id": "EDGE_SAME"}]},
    )

    assert response.status_code == 422
    status = simulator_client.get("/api/v1/status").json()
    assert {item["device_id"] for item in status["mappings"]} == {"EDGE_100", "EDGE_200"}


def test_import_wildtrack_directory_creates_three_views(simulator_client, tmp_path):
    root = tmp_path / "wildtrack"
    for folder_name in ("C2", "C5", "C6"):
        create_view_images(root / "Wildtrack_dataset" / "Image_subsets" / folder_name, ("00000000", "00000005"))

    response = simulator_client.post("/api/v1/dataset/import", json={"source_dir": str(root)})

    assert response.status_code == 200
    status = simulator_client.get("/api/v1/status").json()
    assert {view["camera_id"] for view in status["dataset"]["views"]} == {"CAM_002", "CAM_005", "CAM_006"}
    assert {item["device_id"] for item in status["mappings"]} == {"EDGE_002", "EDGE_005", "EDGE_006"}
    assert status["dataset"]["batch_count"] == 2
    assert simulator_client.get("/api/v1/devices/EDGE_006/next-capture").status_code == 200


def test_import_rejects_directory_without_required_views(simulator_client, tmp_path):
    root = tmp_path / "incomplete"
    create_view_images(root / "Image_subsets" / "C2", ("00000000",))

    response = simulator_client.post("/api/v1/dataset/import", json={"source_dir": str(root)})

    assert response.status_code == 422


def test_import_wildtrack_directory_limits_frames_without_accumulating(simulator_client, tmp_path):
    root = tmp_path / "wildtrack"
    frames = ("00000030", "00000000", "00000045", "00000015")
    for folder_name in ("C2", "C5", "C6"):
        create_view_images(root / "Wildtrack_dataset" / "Image_subsets" / folder_name, frames)

    first = simulator_client.post(
        "/api/v1/dataset/import",
        json={"source_dir": str(root), "images_per_view": 2},
    )
    assert first.status_code == 200, first.text
    status = first.json()
    assert status["batch_count"] == 2
    assert {view["image_count"] for view in status["views"]} == {2}
    batch = simulator_client.get("/api/v1/batches/current").json()
    assert batch["frame_id"] == "00000000"
    stepped = simulator_client.post("/api/v1/control/step").json()
    assert stepped["frame_id"] == "00000015"

    # 再次导入更大的张数只更新上限，不从已有结果继续追加
    second = simulator_client.post(
        "/api/v1/dataset/import",
        json={"source_dir": str(root), "images_per_view": 3},
    )
    assert second.status_code == 200, second.text
    status = second.json()
    assert status["batch_count"] == 3
    assert {view["image_count"] for view in status["views"]} == {3}
    assert simulator_client.get("/api/v1/batches/current").json()["frame_id"] == "00000000"

    # 张数为 0 或留空时导入目录内全部图片
    all_images = simulator_client.post(
        "/api/v1/dataset/import",
        json={"source_dir": str(root), "images_per_view": 0},
    )
    assert all_images.status_code == 200, all_images.text
    assert all_images.json()["batch_count"] == 4

    # 请求张数超过目录内图片数时按实际可用数量导入
    capped = simulator_client.post(
        "/api/v1/dataset/import",
        json={"source_dir": str(root), "images_per_view": 10},
    )
    assert capped.status_code == 200, capped.text
    assert capped.json()["batch_count"] == 4

    invalid = simulator_client.post(
        "/api/v1/dataset/import",
        json={"source_dir": str(root), "images_per_view": -1},
    )
    assert invalid.status_code == 422
