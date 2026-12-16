"""CrowdLens Simulator 服务与本地上传接收端。"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = APP_ROOT / "data"
RECEIVE_ROOT = DATA_ROOT / "received"
CACHE_ROOT = DATA_ROOT / "jpeg-cache"
SCHEMA_PATH = PROJECT_ROOT / "packages" / "contracts" / "capture.schema.json"
DATASET_ROOT = Path(os.environ.get("CROWDLENS_DATASET_DIR", PROJECT_ROOT / "datasets" / "wildtrack"))
CAMERAS = {"c2": "CAM_002", "c5": "CAM_005", "c6": "CAM_006"}
DEVICES = {camera_id: f"EDGE_{camera_id[-3:]}" for camera_id in CAMERAS.values()}
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())

state_lock = threading.Lock()
state: dict[str, Any] = {
    "playing": False,
    "interval_ms": 1000,
    "frame_index": 0,
    "mqtt": {"host": "127.0.0.1", "port": 1883, "connected": False},
    "mappings": [{"camera_id": camera_id, "device_id": device_id, "online": False} for camera_id, device_id in DEVICES.items()],
    "records": [],
    "mqtt_logs": [],
    "last_advanced_at": None,
}
dataset_cache: dict[str, Any] = {"root": None, "batches": []}
mqtt_client: Any = None
mqtt_lock = threading.Lock()


def get_iso_time() -> str:
    """获取当前 UTC 时间。"""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def find_image_dirs(root: Path) -> dict[str, Path]:
    """查找 WILDTRACK 三个指定视角的图像目录。"""
    # 先检查官方压缩包常见的固定目录布局。
    candidates = [root, root / "Image_subsets", root / "WILDTRACK" / "Image_subsets"]
    result: dict[str, Path] = {}
    for candidate in candidates:
        for view in CAMERAS:
            for name in (view.upper(), view, f"Camera{view[1:]}"):
                folder = candidate / name
                if folder.is_dir() and any(folder.glob("*.png")):
                    result[view] = folder
        if len(result) == len(CAMERAS):
            return result

    # 固定布局未命中时，再递归查找对应视角目录。
    for view in CAMERAS:
        matches = [path for path in root.rglob("*") if path.is_dir() and path.name.casefold() in {view, view.upper().casefold()} and any(path.glob("*.png"))]
        if matches:
            result[view] = matches[0]
    return result


def load_dataset() -> dict[str, Any]:
    """扫描同步帧并更新本地数据集索引。"""
    if dataset_cache.get("root") == str(DATASET_ROOT):
        return dataset_cache

    # 数据集不完整时清空可用批次，避免旧索引继续参与回放。
    image_dirs = find_image_dirs(DATASET_ROOT)
    if len(image_dirs) != len(CAMERAS):
        dataset_cache.update({"root": str(DATASET_ROOT), "batches": [], "views_found": sorted(image_dirs)})
        return dataset_cache

    # 按视角建立源帧索引，并仅保留三个视角共有的同名帧。
    image_maps: dict[str, dict[str, Path]] = {}
    for view, folder in image_dirs.items():
        image_maps[view] = {path.stem: path for path in folder.iterdir() if path.suffix.lower() == ".png" and path.is_file()}
    frame_ids = sorted(set.intersection(*(set(files) for files in image_maps.values())), key=lambda value: (int(value) if value.isdigit() else -1, value))
    dataset_cache.update({"root": str(DATASET_ROOT), "batches": frame_ids, "views_found": sorted(image_dirs), "image_dirs": image_dirs, "image_maps": image_maps})
    return dataset_cache


def get_dataset_status() -> dict[str, Any]:
    """返回 WILDTRACK 导入与同步帧状态。"""
    dataset = load_dataset()
    batches = dataset["batches"]
    return {
        "root": dataset["root"],
        "ready": bool(batches),
        "views": dataset.get("views_found", []),
        "batch_count": len(batches),
        "current_frame_id": batches[state["frame_index"] % len(batches)] if batches else None,
        "source": "WILDTRACK official dataset" if batches else "not imported",
        "source_timestamp_policy": "null; dataset does not provide absolute frame timestamps",
    }


def get_current_batch() -> dict[str, Any]:
    """返回当前同步批次的三视角图像及元数据。"""
    dataset = load_dataset()
    frame_ids = dataset["batches"]
    if not frame_ids:
        raise HTTPException(status_code=409, detail="Import WILDTRACK Image_subsets C2, C5 and C6 first")

    # 同一批次复用 PC 推进时生成的事件时间，不把源帧编号当作时间戳。
    frame_id = frame_ids[state["frame_index"] % len(frame_ids)]
    if state["last_advanced_at"] is None:
        state["last_advanced_at"] = get_iso_time()
    captured_at = state["last_advanced_at"]
    # 按源帧编号读取三个视角，并按上传契约提供 JPEG 与源侧元数据。
    cameras = []
    for view in CAMERAS:
        source_path = dataset["image_maps"][view][frame_id]
        cache_path = CACHE_ROOT / f"{view}_{frame_id}.jpg"
        CACHE_ROOT.mkdir(parents=True, exist_ok=True)
        if not cache_path.exists() or cache_path.stat().st_mtime < source_path.stat().st_mtime:
            with Image.open(source_path) as source_image:
                source_image.convert("RGB").save(cache_path, format="JPEG", quality=90, optimize=True)
        cameras.append({
            "view": view,
            "camera_id": CAMERAS[view],
            "device_id": next((item["device_id"] for item in state["mappings"] if item["camera_id"] == CAMERAS[view]), DEVICES[CAMERAS[view]]),
            "image_id": f"{view}_{frame_id}",
            "image_url": f"/api/v1/images/{view}_{frame_id}",
            "metadata": {
                "session_id": "SESSION_WILDTRACK",
                "scene_id": "SCENE_ETH",
                "batch_id": f"WILDTRACK_{int(frame_id):06d}" if frame_id.isdigit() else f"WILDTRACK_{frame_id}",
                "sequence": int(frame_id) if frame_id.isdigit() else state["frame_index"],
                "source": "simulation",
                "calibration_id": f"CAL_{CAMERAS[view]}_V1",
                "captured_at": captured_at,
                "source_frame_id": frame_id,
                "source_timestamp": None,
            },
            "width": 1920,
            "height": 1080,
        })
    return {"frame_index": state["frame_index"], "frame_id": frame_id, "captured_at": captured_at, "cameras": cameras}


def add_record(record: dict[str, Any]) -> None:
    """保存最近的 HTTP 与 MQTT 传输记录。"""
    with state_lock:
        state["records"].insert(0, record)
        del state["records"][200:]


def add_mqtt_log(message: dict[str, Any]) -> None:
    """保存一条 MQTT 主题或消息记录。"""
    with state_lock:
        state["mqtt_logs"].insert(0, message)
        del state["mqtt_logs"][200:]


def receive_mqtt_image(topic: str, envelope: dict[str, Any]) -> None:
    """校验并保存 Edge 发来的 MQTT 小图。"""
    if envelope.get("direction") != "edge_to_pc":
        add_mqtt_log({"time": get_iso_time(), "topic": topic, "direction": "edge-to-pc", "message": "Ignored image with an unexpected direction"})
        return

    packet = envelope.get("metadata")
    if not isinstance(packet, dict):
        raise ValueError("metadata must be a CapturePacket V1 object")
    expected_topic = f"crowdlens/v1/devices/{packet.get('device_id')}/test/image"
    if topic != expected_topic:
        raise ValueError("MQTT topic device does not match CapturePacket device_id")
    # MQTT 实验沿用 CapturePacket V1，并校验主题设备与元数据身份一致。
    errors = sorted(VALIDATOR.iter_errors(packet), key=lambda error: list(error.path))
    if errors:
        raise ValueError("CapturePacket V1 validation failed: " + "; ".join(error.message for error in errors[:3]))

    # 解码并核对图像内容后，才将测试文件与传输记录写入本地目录。
    image_bytes = base64.b64decode(envelope.get("image_base64", ""), validate=True)
    with Image.open(io.BytesIO(image_bytes)) as source_image:
        source_image.verify()
    with Image.open(io.BytesIO(image_bytes)) as source_image:
        width, height = source_image.size
        image_format = source_image.format
    if image_format != "JPEG" or packet["image"] != {"width": width, "height": height, "format": "jpeg"}:
        raise ValueError("CapturePacket image dimensions and format do not match the JPEG")

    capture_id = packet["capture_id"]
    mqtt_receive_root = RECEIVE_ROOT / "mqtt"
    mqtt_receive_root.mkdir(parents=True, exist_ok=True)
    image_path = mqtt_receive_root / f"{capture_id}.jpg"
    metadata_path = mqtt_receive_root / f"{capture_id}.json"
    image_path.write_bytes(image_bytes)
    metadata_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
    received_at = get_iso_time()
    record = {
        "time": received_at,
        "direction": "edge-to-pc",
        "protocol": "MQTT QoS 1",
        "device_id": packet["device_id"],
        "camera_id": packet["camera_id"],
        "batch_id": packet["batch_id"],
        "capture_id": capture_id,
        "image_bytes": len(image_bytes),
        "payload_bytes": len(json.dumps(envelope, separators=(",", ":")).encode("utf-8")),
        "duration_ms": None,
        "sha256": hashlib.sha256(image_bytes).hexdigest(),
        "status": "accepted",
    }
    add_record(record)
    add_mqtt_log({"time": received_at, "topic": topic, "direction": "edge-to-pc", "message": f"Accepted {len(image_bytes)} JPEG bytes · SHA-256 {record['sha256'][:16]}"})


def connect_mqtt() -> None:
    """连接可选的 MQTT 测试 Broker。"""
    global mqtt_client
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        state["mqtt"].update({"connected": False, "error": "Install simulator requirements to enable MQTT"})
        return

    with mqtt_lock:
        if mqtt_client is not None:
            mqtt_client.loop_stop()
            mqtt_client.disconnect()
        settings = state["mqtt"]
        mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"crowdlens-simulator-{uuid.uuid4().hex[:8]}")

        # 建立连接后订阅状态与小图主题。
        def handle_connect(client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
            state["mqtt"].update({"connected": reason_code == 0, "error": None if reason_code == 0 else str(reason_code)})
            if reason_code == 0:
                client.subscribe("crowdlens/v1/devices/+/status", qos=1)
                client.subscribe("crowdlens/v1/devices/+/test/image", qos=1)
                add_mqtt_log({"time": get_iso_time(), "topic": "broker", "direction": "system", "message": "Connected and subscribed"})

        # 将 Broker 异常断开反映到连接状态与消息日志。
        def handle_disconnect(_client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
            if reason_code != 0:
                state["mqtt"].update({"connected": False, "error": str(reason_code)})
                add_mqtt_log({"time": get_iso_time(), "topic": "broker", "direction": "system", "message": f"Disconnected: {reason_code}"})

        # 按主题分别处理设备状态与 MQTT 图像信封。
        def handle_message(_client: Any, _userdata: Any, message: Any) -> None:
            received_at = get_iso_time()
            try:
                content = message.payload.decode("utf-8")
            except UnicodeDecodeError:
                content = f"binary {len(message.payload)} bytes"
                add_mqtt_log({"time": received_at, "topic": message.topic, "direction": "edge-to-pc", "message": content})
                return

            if message.topic.endswith("/status"):
                try:
                    device_status = json.loads(content)
                    device_id = device_status.get("device_id")
                    for mapping in state["mappings"]:
                        if mapping["device_id"] == device_id:
                            mapping["online"] = device_status.get("status") == "online"
                    add_mqtt_log({"time": received_at, "topic": message.topic, "direction": "edge-to-pc", "message": f"{device_id}: {device_status.get('status', 'unknown')}"})
                except (json.JSONDecodeError, AttributeError) as error:
                    add_mqtt_log({"time": received_at, "topic": message.topic, "direction": "edge-to-pc", "message": f"Invalid status message: {error}"})
                return

            try:
                envelope = json.loads(content)
                receive_mqtt_image(message.topic, envelope)
            except (json.JSONDecodeError, ValueError, OSError, UnidentifiedImageError, TypeError, AttributeError) as error:
                add_mqtt_log({"time": received_at, "topic": message.topic, "direction": "edge-to-pc", "message": f"Rejected MQTT image: {error}"})

        mqtt_client.on_connect = handle_connect
        mqtt_client.on_disconnect = handle_disconnect
        mqtt_client.on_message = handle_message
        try:
            mqtt_client.connect(settings["host"], int(settings["port"]), keepalive=30)
            mqtt_client.loop_start()
        except OSError as error:
            state["mqtt"].update({"connected": False, "error": str(error)})


async def run_scheduler() -> None:
    """按配置周期统一推进当前同步批次。"""
    while True:
        await asyncio.sleep(max(0.2, state["interval_ms"] / 1000))
        # 只有回放已启动且数据集有效时，才由 PC 推进同步帧。
        if state["playing"] and dataset_cache.get("batches"):
            state["frame_index"] = (state["frame_index"] + 1) % len(dataset_cache["batches"])
            state["last_advanced_at"] = get_iso_time()
            publish_batch_commands()


def publish_batch_commands() -> None:
    """通知已绑定手机当前由 PC 推进的同步批次。"""
    if mqtt_client is None or not state["mqtt"].get("connected"):
        return
    try:
        batch = get_current_batch()
    except HTTPException:
        return
    # 同一批次分别通知绑定到各逻辑视角的设备。
    for camera in batch["cameras"]:
        command = {
            "command_id": str(uuid.uuid4()),
            "command": "capture_batch",
            "batch_id": camera["metadata"]["batch_id"],
            "sequence": camera["metadata"]["sequence"],
            "source_frame_id": camera["metadata"]["source_frame_id"],
            "captured_at": batch["captured_at"],
        }
        topic = f"crowdlens/v1/devices/{camera['device_id']}/commands"
        result = mqtt_client.publish(topic, json.dumps(command, separators=(",", ":")), qos=1, retain=False)
        if result.rc == 0:
            add_mqtt_log({"time": get_iso_time(), "topic": topic, "direction": "pc-to-edge", "message": f"Batch {command['batch_id']} notified"})


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """管理回放调度器与 MQTT 客户端的应用生命周期。"""
    # 服务启动时启动调度器并连接可用 Broker。
    scheduler = asyncio.create_task(run_scheduler())
    connect_mqtt()
    yield
    # 服务关闭时停止后台任务并释放 Broker 连接。
    scheduler.cancel()
    if mqtt_client is not None:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()


app = FastAPI(title="CrowdLens Simulator", version="1.0.0", lifespan=lifespan)
STATIC_ROOT = APP_ROOT / "static"
app.mount("/static", StaticFiles(directory=STATIC_ROOT), name="static")


# 返回 Simulator 控制台页面。
@app.get("/")
def get_dashboard() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")


# 返回数据集、回放、设备和传输服务状态。
@app.get("/api/v1/status")
def get_status() -> dict[str, Any]:
    return {"service": "CrowdLens Simulator", "time": get_iso_time(), "dataset": get_dataset_status(), "playing": state["playing"], "interval_ms": state["interval_ms"], "frame_index": state["frame_index"], "mappings": state["mappings"], "mqtt": state["mqtt"], "record_count": len(state["records"])}


# 返回 PC 当前推进的同步批次。
@app.get("/api/v1/batches/current")
def get_batch() -> dict[str, Any]:
    return get_current_batch()


# 导入本地 WILDTRACK 三视角目录并重置回放位置。
@app.post("/api/v1/dataset/import")
def import_dataset(payload: dict[str, str]) -> dict[str, Any]:
    global DATASET_ROOT
    source_dir = Path(payload.get("source_dir", "")).expanduser()
    if not source_dir.is_absolute():
        source_dir = PROJECT_ROOT / source_dir
    if not source_dir.is_dir():
        raise HTTPException(status_code=422, detail="Dataset directory does not exist")
    image_dirs = find_image_dirs(source_dir)
    if set(image_dirs) != set(CAMERAS):
        raise HTTPException(status_code=422, detail="Expected Image_subsets/C2, C5 and C6 with PNG frames")

    DATASET_ROOT = source_dir
    dataset_cache.clear()
    state["frame_index"] = 0
    state["last_advanced_at"] = None
    state["playing"] = False
    dataset = load_dataset()
    if not dataset["batches"]:
        raise HTTPException(status_code=422, detail="The three views do not contain matching source frame names")
    return get_dataset_status()


# 为指定设备返回其绑定视角的当前图像与源元数据。
@app.get("/api/v1/devices/{device_id}/next-capture")
def get_next_capture(device_id: str) -> dict[str, Any]:
    batch = get_current_batch()
    camera = next((item for item in batch["cameras"] if item["device_id"] == device_id), None)
    if camera is None:
        raise HTTPException(status_code=404, detail=f"No camera is mapped to {device_id}")
    return {**camera, "captured_at": batch["captured_at"]}


# 返回指定源帧转换后的 JPEG 图像。
@app.get("/api/v1/images/{image_id}")
def get_image(image_id: str) -> FileResponse:
    match = re.fullmatch(r"(c2|c5|c6)_(.+)", image_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Image was not found")
    get_dataset_status()
    source_path = dataset_cache.get("image_maps", {}).get(match.group(1), {}).get(match.group(2))
    if source_path is None:
        raise HTTPException(status_code=404, detail="Image was not found")
    cache_path = CACHE_ROOT / f"{image_id}.jpg"
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    if not cache_path.exists() or cache_path.stat().st_mtime < source_path.stat().st_mtime:
        with Image.open(source_path) as source_image:
            source_image.convert("RGB").save(cache_path, format="JPEG", quality=90, optimize=True)
    return FileResponse(cache_path, media_type="image/jpeg", filename=f"{image_id}.jpg")


# 启动 PC 统一回放调度。
@app.post("/api/v1/control/play")
def start_playback() -> dict[str, Any]:
    if not get_dataset_status()["ready"]:
        raise HTTPException(status_code=409, detail="Import the three WILDTRACK views before starting playback")
    state["playing"] = True
    return {"playing": True}


# 暂停 PC 统一回放调度。
@app.post("/api/v1/control/pause")
def pause_playback() -> dict[str, Any]:
    state["playing"] = False
    return {"playing": False}


# 将同步批次向前推进一帧并通知已绑定设备。
@app.post("/api/v1/control/step")
def advance_batch() -> dict[str, Any]:
    batches = load_dataset()["batches"]
    if not batches:
        raise HTTPException(status_code=409, detail="Import the three WILDTRACK views before advancing")
    state["frame_index"] = (state["frame_index"] + 1) % len(batches)
    state["last_advanced_at"] = get_iso_time()
    batch = get_current_batch()
    publish_batch_commands()
    return batch


# 将同步批次向后退一帧并通知已绑定设备。
@app.post("/api/v1/control/previous")
def return_to_previous_batch() -> dict[str, Any]:
    batches = load_dataset()["batches"]
    if not batches:
        raise HTTPException(status_code=409, detail="Import the three WILDTRACK views before moving backward")
    state["frame_index"] = (state["frame_index"] - 1) % len(batches)
    state["last_advanced_at"] = get_iso_time()
    batch = get_current_batch()
    publish_batch_commands()
    return batch


# 更新自动回放的帧间隔。
@app.put("/api/v1/control/interval")
def update_interval(payload: dict[str, int]) -> dict[str, Any]:
    interval_ms = payload.get("interval_ms", 1000)
    if not 200 <= interval_ms <= 60000:
        raise HTTPException(status_code=422, detail="interval_ms must be between 200 and 60000")
    state["interval_ms"] = interval_ms
    return {"interval_ms": interval_ms}


# 更新三个逻辑视角与物理设备的绑定。
@app.put("/api/v1/devices/mappings")
def update_mappings(payload: dict[str, list[dict[str, str]]]) -> dict[str, Any]:
    mappings = payload.get("mappings", [])
    if {item.get("camera_id") for item in mappings} != set(CAMERAS.values()) or any(not item.get("device_id", "").strip() for item in mappings):
        raise HTTPException(status_code=422, detail="Provide one non-empty device_id for CAM_002, CAM_005 and CAM_006")
    if len({item["device_id"] for item in mappings}) != len(mappings):
        raise HTTPException(status_code=422, detail="Device IDs must be unique")
    state["mappings"] = [{"camera_id": item["camera_id"], "device_id": item["device_id"].strip(), "online": False} for item in mappings]
    return {"mappings": state["mappings"]}


# 返回最近的 HTTP 与 MQTT 图像传输记录。
@app.get("/api/v1/records")
def get_records() -> dict[str, Any]:
    return {"records": state["records"]}


# 返回 Broker 连接状态与 MQTT 消息日志。
@app.get("/api/v1/mqtt")
def get_mqtt_status() -> dict[str, Any]:
    return {**state["mqtt"], "logs": state["mqtt_logs"]}


# 更新 Broker 地址并重新建立连接。
@app.put("/api/v1/mqtt")
def update_mqtt_config(payload: dict[str, Any]) -> dict[str, Any]:
    host = str(payload.get("host", "")).strip()
    port = int(payload.get("port", 1883))
    if not host or not 1 <= port <= 65535:
        raise HTTPException(status_code=422, detail="Enter a valid MQTT host and port")
    state["mqtt"].update({"host": host, "port": port})
    connect_mqtt()
    return state["mqtt"]


# 将当前指定视角缩小后通过 MQTT 发送给绑定设备。
@app.post("/api/v1/mqtt/test-image")
def send_mqtt_test(payload: dict[str, str]) -> dict[str, Any]:
    if mqtt_client is None or not state["mqtt"].get("connected"):
        raise HTTPException(status_code=503, detail=f"MQTT broker unavailable: {state['mqtt'].get('error', 'not connected')}")
    batch = get_current_batch()
    view = payload.get("view", "c2")
    camera = next((item for item in batch["cameras"] if item["view"] == view), None)
    if camera is None:
        raise HTTPException(status_code=404, detail="View was not found")
    # MQTT 实验限制图像尺寸，并使用 CapturePacket V1 记录实际 JPEG 尺寸。
    image_response_path = get_image_path(camera["image_id"])
    with Image.open(image_response_path) as source_image:
        source_image.thumbnail((640, 360))
        image_buffer = io.BytesIO()
        source_image.convert("RGB").save(image_buffer, format="JPEG", quality=65, optimize=True)
        image_bytes = image_buffer.getvalue()
        width, height = source_image.size
    capture_id = str(uuid.uuid4())
    now = get_iso_time()
    metadata = {
        "schema_version": "1.0",
        "capture_id": capture_id,
        "session_id": camera["metadata"]["session_id"],
        "scene_id": camera["metadata"]["scene_id"],
        "device_id": camera["device_id"],
        "camera_id": camera["camera_id"],
        "batch_id": camera["metadata"]["batch_id"],
        "sequence": camera["metadata"]["sequence"],
        "source": "simulation",
        "calibration_id": camera["metadata"]["calibration_id"],
        "captured_at": camera["metadata"]["captured_at"],
        "sent_at": now,
        "source_frame_id": camera["metadata"]["source_frame_id"],
        "source_timestamp": None,
        "image": {"width": width, "height": height, "format": "jpeg"},
    }
    # 信封同时记录方向、原图字节内容和编码后的 JSON 负载大小。
    envelope = {"message_id": str(uuid.uuid4()), "metadata": metadata, "image_base64": base64.b64encode(image_bytes).decode("ascii"), "direction": "pc_to_edge"}
    encoded = json.dumps(envelope, separators=(",", ":")).encode("utf-8")
    started = time.perf_counter()
    topic = f"crowdlens/v1/devices/{camera['device_id']}/test/image"
    # QoS 1 发布完成后再生成本地校验记录。
    result = mqtt_client.publish(topic, encoded, qos=1, retain=False)
    if result.rc != 0:
        raise HTTPException(status_code=503, detail=f"MQTT publish failed: {result.rc}")
    result.wait_for_publish(timeout=5)
    if not result.is_published():
        raise HTTPException(status_code=504, detail="MQTT QoS 1 publish did not complete within five seconds")
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    record = {"time": get_iso_time(), "direction": "pc-to-edge", "protocol": "MQTT QoS 1", "device_id": camera["device_id"], "camera_id": camera["camera_id"], "batch_id": camera["metadata"]["batch_id"], "image_bytes": len(image_bytes), "payload_bytes": len(encoded), "duration_ms": duration_ms, "sha256": hashlib.sha256(image_bytes).hexdigest(), "status": "published"}
    add_record(record)
    add_mqtt_log({"time": record["time"], "topic": topic, "direction": record["direction"], "message": f"{len(image_bytes)} image bytes; {len(encoded)} envelope bytes"})
    return record


def get_image_path(image_id: str) -> Path:
    """获取已转换 JPEG 的本地路径。"""
    get_image(image_id)
    return CACHE_ROOT / f"{image_id}.jpg"


@app.post("/api/v1/test/uploads")
async def receive_test_upload(request: Request, image: UploadFile = File(...), metadata: str = Form(...)) -> dict[str, Any]:
    try:
        packet = json.loads(metadata)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail=f"metadata must be valid JSON: {error.msg}") from error
    # 上传接收端直接校验阶段二共用的 CapturePacket V1 契约。
    errors = sorted(VALIDATOR.iter_errors(packet), key=lambda error: list(error.path))
    if errors:
        raise HTTPException(status_code=422, detail={"message": "CapturePacket V1 validation failed", "errors": [error.message for error in errors]})

    # 校验 JPEG 可解码，且文件真实尺寸与元数据一致。
    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(status_code=422, detail="image must not be empty")
    try:
        with Image.open(io.BytesIO(image_bytes)) as image_file:
            image_file.verify()
        with Image.open(io.BytesIO(image_bytes)) as image_file:
            width, height = image_file.size
            image_format = image_file.format
    except (UnidentifiedImageError, OSError) as error:
        raise HTTPException(status_code=422, detail="image must be a decodable JPEG") from error
    if image_format != "JPEG" or packet["image"] != {"width": width, "height": height, "format": "jpeg"}:
        raise HTTPException(status_code=422, detail="metadata image dimensions and format must match the JPEG")

    # 通过契约校验后保存原始上传文件并登记字节数与 SHA-256。
    RECEIVE_ROOT.mkdir(parents=True, exist_ok=True)
    capture_id = packet["capture_id"]
    image_path = RECEIVE_ROOT / f"{capture_id}.jpg"
    metadata_path = RECEIVE_ROOT / f"{capture_id}.json"
    image_path.write_bytes(image_bytes)
    metadata_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
    record = {"time": get_iso_time(), "direction": "edge-to-pc", "protocol": "HTTP multipart", "device_id": packet["device_id"], "camera_id": packet["camera_id"], "batch_id": packet["batch_id"], "capture_id": capture_id, "image_bytes": len(image_bytes), "payload_bytes": int(request.headers.get("content-length", len(image_bytes))), "duration_ms": None, "sha256": hashlib.sha256(image_bytes).hexdigest(), "status": "accepted"}
    add_record(record)
    return {"capture_id": capture_id, "accepted": True, "received_at": record["time"], "image_bytes": len(image_bytes), "sha256": record["sha256"]}

