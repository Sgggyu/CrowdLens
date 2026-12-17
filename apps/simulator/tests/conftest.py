import importlib
import json
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from simulator import config as simulator_config
from simulator.dataset_manager import DatasetManager
from simulator.mqtt_bridge import MqttBridge
from simulator.playback_manager import PlaybackManager
from simulator.upload_receiver import UploadReceiver

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def create_capture_packet(image_width=16, image_height=12, device_id="EDGE_001", camera_id="CAM_001"):
    """创建用于接口测试的 V1 元数据。"""
    packet = json.loads((PROJECT_ROOT / "packages/contracts/capture.example.json").read_text())
    packet["capture_id"] = str(uuid.uuid4())
    packet["device_id"] = device_id
    packet["camera_id"] = camera_id
    packet["captured_at"] = datetime.now(timezone.utc).isoformat()
    packet["sent_at"] = datetime.now(timezone.utc).isoformat()
    packet["image"] = {"width": image_width, "height": image_height, "format": "jpeg"}
    return packet


def create_jpeg(image_width=16, image_height=12):
    """创建指定尺寸的测试 JPEG。"""
    image_buffer = BytesIO()
    Image.new("RGB", (image_width, image_height), color=(30, 120, 80)).save(image_buffer, format="JPEG")
    return image_buffer.getvalue()


def create_view_images(folder, frame_ids=("00000000", "00000010"), image_format="PNG"):
    """在目录中生成指定源帧编号的测试图片。"""
    folder.mkdir(parents=True, exist_ok=True)
    suffix = ".png" if image_format == "PNG" else ".jpg"
    for frame_id in frame_ids:
        Image.new("RGB", (16, 12), color=(50, 80, 120)).save(folder / f"{frame_id}{suffix}", format=image_format)
    return folder


def create_view_payload(image_dir, camera_id="CAM_100", device_id="EDGE_100", **extra):
    """创建视角条目接口请求内容。"""
    payload = {
        "name": f"测试视角 {camera_id}",
        "camera_id": camera_id,
        "device_id": device_id,
        "image_dir": str(image_dir),
        "session_id": "",
        "scene_id": "",
        "calibration_id": "",
    }
    payload.update(extra)
    return payload


@pytest.fixture
def simulator_context(tmp_path, monkeypatch):
    """创建隔离的 Simulator 业务对象并替换主模块引用。"""
    # 在导入主模块前重定向运行数据路径，避免测试读写仓库本地数据
    monkeypatch.setattr(simulator_config, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(simulator_config, "CACHE_ROOT", tmp_path / "cache")
    monkeypatch.setattr(simulator_config, "RECEIVE_ROOT", tmp_path / "received")
    monkeypatch.setattr(simulator_config, "DEFAULT_WILDTRACK_DIR", tmp_path / "default_wildtrack")
    main_module = importlib.import_module("simulator.main")

    dataset_manager = DatasetManager(tmp_path / "config.json", tmp_path / "cache", tmp_path)
    mqtt_bridge = MqttBridge()
    playback_manager = PlaybackManager(dataset_manager, mqtt_bridge.publish_batch_commands)
    upload_receiver = UploadReceiver(tmp_path / "received", simulator_config.SCHEMA_PATH)
    monkeypatch.setattr(mqtt_bridge, "connect", lambda: None)
    monkeypatch.setattr(main_module, "dataset_manager", dataset_manager)
    monkeypatch.setattr(main_module, "mqtt_bridge", mqtt_bridge)
    monkeypatch.setattr(main_module, "playback_manager", playback_manager)
    monkeypatch.setattr(main_module, "upload_receiver", upload_receiver)
    return SimpleNamespace(
        main=main_module,
        dataset_manager=dataset_manager,
        mqtt_bridge=mqtt_bridge,
        playback_manager=playback_manager,
        upload_receiver=upload_receiver,
        received_root=tmp_path / "received",
    )


@pytest.fixture
def simulator_client(simulator_context):
    """创建带生命周期的 FastAPI 测试客户端。"""
    with TestClient(simulator_context.main.app) as client:
        yield client
