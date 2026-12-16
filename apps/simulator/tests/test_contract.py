import base64
import json
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

from simulator import main


def create_capture_packet(image_width=16, image_height=12):
    """创建用于接口测试的 V1 元数据。"""
    project_root = Path(__file__).resolve().parents[3]
    packet = json.loads((project_root / "packages/contracts/capture.example.json").read_text())
    packet["capture_id"] = str(uuid.uuid4())
    packet["captured_at"] = datetime.now(timezone.utc).isoformat()
    packet["sent_at"] = datetime.now(timezone.utc).isoformat()
    packet["image"] = {"width": image_width, "height": image_height, "format": "jpeg"}
    return packet


def create_jpeg(image_width=16, image_height=12):
    """创建指定尺寸的测试 JPEG。"""
    image_buffer = BytesIO()
    Image.new("RGB", (image_width, image_height), color=(30, 120, 80)).save(image_buffer, format="JPEG")
    return image_buffer.getvalue()


def test_capture_example_matches_shared_schema():
    project_root = Path(__file__).resolve().parents[3]
    schema = json.loads((project_root / "packages/contracts/capture.schema.json").read_text())
    packet = json.loads((project_root / "packages/contracts/capture.example.json").read_text())

    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(packet))

    assert errors == []


def test_capture_ids_are_uuid_values():
    assert str(uuid.UUID("550e8400-e29b-41d4-a716-446655440000")) == "550e8400-e29b-41d4-a716-446655440000"


def test_http_upload_saves_capture_and_returns_public_response(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "RECEIVE_ROOT", tmp_path)
    packet = create_capture_packet()
    image_bytes = create_jpeg()

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/test/uploads",
            files={"image": ("capture.jpg", image_bytes, "image/jpeg")},
            data={"metadata": json.dumps(packet)},
        )

    assert response.status_code == 200
    result = response.json()
    assert result["capture_id"] == packet["capture_id"]
    assert result["accepted"] is True
    assert result["image_bytes"] == len(image_bytes)
    assert len(result["sha256"]) == 64
    assert (tmp_path / f"{packet['capture_id']}.jpg").read_bytes() == image_bytes
    assert json.loads((tmp_path / f"{packet['capture_id']}.json").read_text())["capture_id"] == packet["capture_id"]


def test_http_upload_rejects_mismatched_image_dimensions():
    packet = create_capture_packet(image_width=32, image_height=12)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/test/uploads",
            files={"image": ("capture.jpg", create_jpeg(), "image/jpeg")},
            data={"metadata": json.dumps(packet)},
        )

    assert response.status_code == 422
    assert "dimensions" in response.json()["detail"]


def test_dataset_batches_match_source_frame_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATASET_ROOT", tmp_path)
    monkeypatch.setattr(main, "CACHE_ROOT", tmp_path / "cache")
    main.dataset_cache.clear()
    main.state["frame_index"] = 0
    main.state["last_advanced_at"] = None
    for view in ("C2", "C5", "C6"):
        view_path = tmp_path / "Image_subsets" / view
        view_path.mkdir(parents=True)
        Image.new("RGB", (16, 12), color=(50, 80, 120)).save(view_path / "00000125.png")

    with TestClient(main.app) as client:
        response = client.get("/api/v1/batches/current")

    assert response.status_code == 200
    batch = response.json()
    assert batch["frame_id"] == "00000125"
    assert {camera["view"] for camera in batch["cameras"]} == {"c2", "c5", "c6"}
    assert all(camera["metadata"]["source_frame_id"] == "00000125" for camera in batch["cameras"])
    assert all(camera["metadata"]["source_timestamp"] is None for camera in batch["cameras"])


def test_mqtt_edge_image_is_schema_validated_and_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "RECEIVE_ROOT", tmp_path)
    packet = create_capture_packet()
    image_bytes = create_jpeg()
    envelope = {
        "message_id": str(uuid.uuid4()),
        "metadata": packet,
        "image_base64": base64.b64encode(image_bytes).decode("ascii"),
        "direction": "edge_to_pc",
    }

    main.receive_mqtt_image("crowdlens/v1/devices/EDGE_001/test/image", envelope)

    assert (tmp_path / "mqtt" / f"{packet['capture_id']}.jpg").read_bytes() == image_bytes
    assert main.state["records"][0]["sha256"]


def test_mqtt_edge_image_rejects_non_v1_packet():
    with pytest.raises(ValueError, match="CapturePacket V1"):
        main.receive_mqtt_image("crowdlens/v1/devices/EDGE_001/test/image", {"metadata": {}, "image_base64": "", "direction": "edge_to_pc"})


def test_mqtt_edge_image_rejects_device_topic_mismatch():
    packet = create_capture_packet()
    envelope = {"metadata": packet, "image_base64": "", "direction": "edge_to_pc"}

    with pytest.raises(ValueError, match="topic device"):
        main.receive_mqtt_image("crowdlens/v1/devices/EDGE_OTHER/test/image", envelope)
