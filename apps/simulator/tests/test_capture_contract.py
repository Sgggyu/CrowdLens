import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from conftest import create_capture_packet, create_jpeg

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_capture_example_matches_shared_schema():
    schema = json.loads((PROJECT_ROOT / "packages/contracts/capture.schema.json").read_text())
    packet = json.loads((PROJECT_ROOT / "packages/contracts/capture.example.json").read_text())

    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(packet))

    assert errors == []


def test_http_upload_saves_capture_and_returns_public_response(simulator_context, simulator_client):
    packet = create_capture_packet()
    image_bytes = create_jpeg()

    response = simulator_client.post(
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
    receive_root = simulator_context.received_root
    assert (receive_root / f"{packet['capture_id']}.jpg").read_bytes() == image_bytes
    assert json.loads((receive_root / f"{packet['capture_id']}.json").read_text())["capture_id"] == packet["capture_id"]


def test_http_upload_accepts_multiple_devices(simulator_context, simulator_client):
    for device_id, camera_id in (("EDGE_100", "CAM_100"), ("EDGE_200", "CAM_200")):
        packet = create_capture_packet(device_id=device_id, camera_id=camera_id)
        response = simulator_client.post(
            "/api/v1/test/uploads",
            files={"image": ("capture.jpg", create_jpeg(), "image/jpeg")},
            data={"metadata": json.dumps(packet)},
        )
        assert response.status_code == 200
        assert response.json()["capture_id"] == packet["capture_id"]

    records = simulator_client.get("/api/v1/records").json()["records"]
    assert {record["device_id"] for record in records} == {"EDGE_100", "EDGE_200"}


def test_upload_receiver_handles_concurrent_devices(simulator_context):
    packets = [create_capture_packet(device_id=f"EDGE_{index}", camera_id=f"CAM_{index}") for index in range(6)]
    image_bytes = create_jpeg()

    def upload_packet(packet):
        return simulator_context.upload_receiver.receive_upload(json.dumps(packet), image_bytes, len(image_bytes))

    with ThreadPoolExecutor(max_workers=6) as executor:
        results = list(executor.map(upload_packet, packets))

    assert {result["capture_id"] for result in results} == {packet["capture_id"] for packet in packets}
    for packet in packets:
        assert (simulator_context.received_root / f"{packet['capture_id']}.jpg").read_bytes() == image_bytes
    assert simulator_context.upload_receiver.get_record_count() == len(packets)


def test_dashboard_serves_split_frontend_assets(simulator_client):
    assert simulator_client.get("/").status_code == 200
    styles = simulator_client.get("/static/styles.css")
    script = simulator_client.get("/static/app.js")
    assert styles.status_code == 200
    assert script.status_code == 200
    assert "autoPublishSwitch" in simulator_client.get("/").text
    assert "autoPublishSwitch" in script.text


def test_http_upload_rejects_mismatched_image_dimensions(simulator_client):
    packet = create_capture_packet(image_width=32, image_height=12)

    response = simulator_client.post(
        "/api/v1/test/uploads",
        files={"image": ("capture.jpg", create_jpeg(), "image/jpeg")},
        data={"metadata": json.dumps(packet)},
    )

    assert response.status_code == 422
    assert "dimensions" in response.json()["detail"]
