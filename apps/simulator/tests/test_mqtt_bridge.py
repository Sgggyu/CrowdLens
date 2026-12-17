import json

from simulator.mqtt_bridge import MqttBridge


class FakePublishResult:
    rc = 0


class FakeMqttClient:
    def __init__(self):
        self.published = []

    def publish(self, topic, payload, qos, retain):
        self.published.append({
            "topic": topic,
            "payload": json.loads(payload),
            "qos": qos,
            "retain": retain,
        })
        return FakePublishResult()


def test_publish_batch_commands_targets_all_bound_devices():
    mqtt_bridge = MqttBridge()
    fake_client = FakeMqttClient()
    mqtt_bridge.client = fake_client
    mqtt_bridge.connected = True
    batch = {
        "captured_at": "2026-12-17T00:00:00.000Z",
        "cameras": [
            {
                "device_id": "EDGE_100",
                "metadata": {
                    "batch_id": "BATCH_00000001",
                    "sequence": 1,
                    "source_frame_id": "00000001",
                },
            },
            {
                "device_id": "EDGE_200",
                "metadata": {
                    "batch_id": "BATCH_00000001",
                    "sequence": 1,
                    "source_frame_id": "00000001",
                },
            },
        ],
    }

    mqtt_bridge.publish_batch_commands(batch)

    assert [item["topic"] for item in fake_client.published] == [
        "crowdlens/v1/devices/EDGE_100/commands",
        "crowdlens/v1/devices/EDGE_200/commands",
    ]
    assert all(item["payload"]["command"] == "capture_batch" for item in fake_client.published)
    assert all(item["qos"] == 1 and item["retain"] is False for item in fake_client.published)


def test_mqtt_api_removes_small_image_endpoint(simulator_client):
    assert simulator_client.post("/api/v1/mqtt/test-image", json={"view": "c2"}).status_code == 404
    response = simulator_client.put("/api/v1/mqtt", json={"host": "", "port": 1883})
    assert response.status_code == 422
    status = simulator_client.get("/api/v1/mqtt")
    assert status.status_code == 200
    assert "logs" in status.json()
