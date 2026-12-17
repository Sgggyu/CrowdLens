import asyncio
from contextlib import suppress

from simulator.dataset_manager import DatasetManager
from simulator.playback_manager import PlaybackManager

from conftest import create_view_images, create_view_payload


def test_control_requires_dataset_and_validates_interval(simulator_client, tmp_path):
    assert simulator_client.post("/api/v1/control/play").status_code == 409
    assert simulator_client.put("/api/v1/control/interval", json={"interval_ms": 100}).status_code == 422
    assert simulator_client.put("/api/v1/control/interval", json={"interval_ms": 70000}).status_code == 422

    view_dir = create_view_images(tmp_path / "view", ("00000000", "00000001"))
    simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir))

    interval_response = simulator_client.put("/api/v1/control/interval", json={"interval_ms": 250})
    assert interval_response.status_code == 200
    assert interval_response.json()["interval_ms"] == 250

    play_response = simulator_client.post("/api/v1/control/play")
    assert play_response.status_code == 200
    assert simulator_client.get("/api/v1/status").json()["playing"] is True
    assert simulator_client.post("/api/v1/control/pause").json()["playing"] is False


def test_manual_step_and_previous_publish_new_batches(simulator_client, tmp_path):
    view_dir = create_view_images(tmp_path / "view", ("00000000", "00000001"))
    simulator_client.post("/api/v1/dataset/views", json=create_view_payload(view_dir))

    first_batch = simulator_client.get("/api/v1/batches/current").json()
    next_batch = simulator_client.post("/api/v1/control/step").json()
    previous_batch = simulator_client.post("/api/v1/control/previous").json()

    assert first_batch["frame_id"] == "00000000"
    assert next_batch["frame_id"] == "00000001"
    assert next_batch["captured_at"].endswith("Z")
    assert previous_batch["frame_id"] == "00000000"


def test_scheduler_auto_publishes_with_updated_interval(tmp_path):
    view_dir = create_view_images(tmp_path / "view", ("00000000", "00000001"))
    dataset_manager = DatasetManager(tmp_path / "config.json", tmp_path / "cache", tmp_path)
    dataset_manager.add_view(create_view_payload(view_dir))
    published_batches = []
    playback_manager = PlaybackManager(dataset_manager, published_batches.append)
    playback_manager.update_interval(200)
    playback_manager.start_playback()

    async def run_scheduler():
        task = asyncio.create_task(playback_manager.run_scheduler())
        await asyncio.sleep(0.55)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    asyncio.run(run_scheduler())

    assert len(published_batches) >= 2
    assert playback_manager.get_playback_status()["playing"] is True
