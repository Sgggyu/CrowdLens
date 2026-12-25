"""CrowdLens Simulator 服务入口与接口路由。"""

from __future__ import annotations

import asyncio
import socket
import sys
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import CACHE_ROOT, CONFIG_PATH, DEFAULT_WILDTRACK_DIR, PROJECT_ROOT, RECEIVE_ROOT, SCHEMA_PATH, STATIC_ROOT
from .dataset_manager import DatasetManager
from .mqtt_bridge import MqttBridge
from .playback_manager import PlaybackManager
from .time_utils import get_iso_time
from .upload_receiver import UploadReceiver

# 创建服务运行所需的数据集、回放、MQTT 与上传接收业务对象
dataset_manager = DatasetManager(CONFIG_PATH, CACHE_ROOT, PROJECT_ROOT, DEFAULT_WILDTRACK_DIR)
mqtt_bridge = MqttBridge()
playback_manager = PlaybackManager(dataset_manager, mqtt_bridge.publish_batch_commands)
upload_receiver = UploadReceiver(RECEIVE_ROOT, SCHEMA_PATH)


# 汇总数据集、回放、设备与传输服务状态
def create_status_payload() -> dict[str, Any]:
    # 汇总数据集与自动发布状态
    dataset_status = dataset_manager.get_dataset_status()
    playback_status = playback_manager.get_playback_status()
    dataset_status["current_frame_id"] = playback_status["current_frame_id"]

    # 按视角条目组合设备在线状态
    mappings = [
        {
            "view_id": view["id"],
            "camera_id": view["camera_id"],
            "name": view["name"],
            "device_id": view["device_id"],
            "online": mqtt_bridge.is_device_online(view["device_id"]),
        }
        for view in dataset_status["views"]
    ]
    return {
        "service": "CrowdLens Simulator",
        "time": get_iso_time(),
        "dataset": dataset_status,
        "playing": playback_status["playing"],
        "interval_ms": playback_status["interval_ms"],
        "frame_index": playback_status["frame_index"],
        "mappings": mappings,
        "mqtt": mqtt_bridge.get_connection_state(),
        "record_count": upload_receiver.get_record_count(),
    }


# 解析 Simulator 启动端口，默认 8000
def resolve_simulator_port() -> int:
    if "--port" in sys.argv:
        port_index = sys.argv.index("--port")
        if port_index + 1 < len(sys.argv):
            try:
                return int(sys.argv[port_index + 1])
            except ValueError:
                pass
    return 8000


# 获取本机局域网 IPv4 地址，用于生成手机端配置地址
def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client_socket:
            client_socket.connect(("8.8.8.8", 80))
            return client_socket.getsockname()[0]
    except OSError:
        return "127.0.0.1"


# 输出 Edge 手机需要填写的连接参数与模拟客户端映射
def print_edge_configuration() -> None:
    port = resolve_simulator_port()
    lan_ip = get_lan_ip()
    simulator_url = f"http://{lan_ip}:{port}"
    broker_host = mqtt_bridge.host
    if broker_host in {"127.0.0.1", "localhost", "0.0.0.0"}:
        broker_host = lan_ip
    mqtt_url = f"tcp://{broker_host}:{mqtt_bridge.port}"
    views = dataset_manager.get_views()

    # 拼接启动时输出的手机端配置清单
    lines = [
        "",
        "=" * 64,
        "CrowdLens Simulator 已启动，Edge 手机端配置参数：",
        f"  控制台:           {simulator_url}",
        f"  接口文档:         {simulator_url}/docs",
        f"  Simulator URL:    {simulator_url}",
        f"  上传接收 URL:     {simulator_url}/api/v1/test/uploads",
        f"  MQTT Broker URL:  {mqtt_url}",
        f"  会话 / 场景:       {dataset_manager.session_id} / {dataset_manager.scene_id}",
    ]
    if views:
        lines.append("  模拟客户端设备 / 摄像头映射:")
        for view in views:
            lines.append(f"    {view['device_id'] or '-'} / {view['camera_id'] or '-'}  ({view['name'] or '-'})")
    else:
        lines.append("  尚未配置视角条目，请先在控制台导入数据集或新增视角")
    lines.append("=" * 64)
    print("\n".join(lines), flush=True)


# 管理自动发布调度与 MQTT 连接的应用生命周期
@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 启动服务时输出手机端配置并启动自动发布调度与 Broker 连接
    print_edge_configuration()
    scheduler = asyncio.create_task(playback_manager.run_scheduler())
    mqtt_bridge.connect()
    yield
    # 关闭服务时停止调度并释放 Broker 连接
    scheduler.cancel()
    mqtt_bridge.close()


app = FastAPI(title="CrowdLens Simulator", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_ROOT), name="static")


# 返回 Simulator 控制台页面
@app.get("/")
def get_dashboard() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")


# 返回数据集、回放、设备和传输服务状态
@app.get("/api/v1/status")
def get_status() -> dict[str, Any]:
    return create_status_payload()


# 返回当前同步批次的图像描述与源侧元数据
@app.get("/api/v1/batches/current")
def get_batch() -> dict[str, Any]:
    try:
        return playback_manager.get_current_batch()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


# 导入包含 WILDTRACK C2、C5、C6 的目录并添加或更新视角条目
@app.post("/api/v1/dataset/import")
def import_dataset(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        dataset_manager.import_wildtrack_views(
            payload.get("source_dir", ""),
            payload.get("images_per_view", 0),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    playback_manager.reset_playback()
    return dataset_manager.get_dataset_status()


# 添加自定义视角条目
@app.post("/api/v1/dataset/views")
def add_dataset_view(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        view = dataset_manager.add_view(payload)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    playback_manager.reset_playback()
    return view


# 更新视角条目
@app.put("/api/v1/dataset/views/{view_id}")
def update_dataset_view(view_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        view = dataset_manager.update_view(view_id, payload)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    playback_manager.reset_playback()
    return view


# 删除视角条目
@app.delete("/api/v1/dataset/views/{view_id}")
def delete_dataset_view(view_id: str) -> dict[str, Any]:
    try:
        dataset_manager.delete_view(view_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    playback_manager.reset_playback()
    return {"deleted": True, "view_id": view_id}


# 重新扫描视角图片目录
@app.post("/api/v1/dataset/refresh")
def refresh_dataset() -> dict[str, Any]:
    dataset_manager.refresh_dataset()
    playback_manager.reset_playback()
    return dataset_manager.get_dataset_status()


# 为指定设备返回其绑定视角的当前图像与源元数据
@app.get("/api/v1/devices/{device_id}/next-capture")
def get_next_capture(device_id: str) -> dict[str, Any]:
    # 查找设备当前绑定的视角条目
    view = dataset_manager.get_view_by_device(device_id)
    if view is None:
        raise HTTPException(status_code=404, detail=f"No camera is mapped to {device_id}")

    # 从当前同步批次中取出该视角的图像描述
    try:
        batch = playback_manager.get_current_batch()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    camera = next((item for item in batch["cameras"] if item["view_id"] == view["id"]), None)
    if camera is None:
        raise HTTPException(status_code=404, detail=f"No image is available for {device_id}")
    return {**camera, "captured_at": batch["captured_at"]}


# 返回指定源帧转换后的 JPEG 图像
@app.get("/api/v1/images/{image_id}")
def get_image(image_id: str) -> FileResponse:
    try:
        cache_path = dataset_manager.get_image_path(image_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Image was not found") from error
    return FileResponse(cache_path, media_type="image/jpeg", filename=cache_path.name)


# 启动自动发布同步帧
@app.post("/api/v1/control/play")
def start_playback() -> dict[str, Any]:
    try:
        playback_manager.start_playback()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"playing": True}


# 暂停自动发布同步帧
@app.post("/api/v1/control/pause")
def pause_playback() -> dict[str, Any]:
    playback_manager.pause_playback()
    return {"playing": False}


# 将同步批次向前推进一帧并通知已绑定设备
@app.post("/api/v1/control/step")
def advance_batch() -> dict[str, Any]:
    try:
        return playback_manager.advance_frame(1)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


# 将同步批次向后退一帧并通知已绑定设备
@app.post("/api/v1/control/previous")
def return_to_previous_batch() -> dict[str, Any]:
    try:
        return playback_manager.advance_frame(-1)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


# 更新自动发布的帧间隔
@app.put("/api/v1/control/interval")
def update_interval(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        interval_ms = int(payload.get("interval_ms", 0))
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail="interval_ms must be an integer") from error
    try:
        interval_ms = playback_manager.update_interval(interval_ms)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"interval_ms": interval_ms}


# 更新视角条目的设备绑定
@app.put("/api/v1/devices/mappings")
def update_mappings(payload: dict[str, Any]) -> dict[str, Any]:
    mappings = payload.get("mappings")
    if not isinstance(mappings, list):
        raise HTTPException(status_code=422, detail="mappings 必须是列表")
    try:
        views = dataset_manager.update_device_mappings(mappings)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    # 返回带在线状态的视角映射列表
    return {
        "mappings": [
            {
                "view_id": view["id"],
                "camera_id": view["camera_id"],
                "name": view["name"],
                "device_id": view["device_id"],
                "online": mqtt_bridge.is_device_online(view["device_id"]),
            }
            for view in views
        ]
    }


# 返回最近的 HTTP 图像传输记录
@app.get("/api/v1/records")
def get_records() -> dict[str, Any]:
    return {"records": upload_receiver.get_records()}


# 返回 Broker 连接状态与 MQTT 消息日志
@app.get("/api/v1/mqtt")
def get_mqtt_status() -> dict[str, Any]:
    return mqtt_bridge.get_status()


# 更新 Broker 地址并重新建立连接
@app.put("/api/v1/mqtt")
def update_mqtt_config(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        host = str(payload.get("host", ""))
        port = int(payload.get("port", 1883))
        return mqtt_bridge.update_config(host, port)
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# 接收 HTTP multipart 上传的 JPEG 与 CapturePacket V1 元数据
@app.post("/api/v1/test/uploads")
async def receive_test_upload(request: Request, image: UploadFile = File(...), metadata: str = Form(...)) -> dict[str, Any]:
    # 读取上传图像与请求负载大小并交给接收端校验
    image_bytes = await image.read()
    payload_bytes = int(request.headers.get("content-length", len(image_bytes)))
    return upload_receiver.receive_upload(metadata, image_bytes, payload_bytes)
