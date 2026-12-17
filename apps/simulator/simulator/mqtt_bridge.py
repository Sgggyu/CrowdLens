"""管理 Simulator 的 MQTT Broker 连接、设备状态与批次命令。"""

from __future__ import annotations

import json
import threading
import uuid
from typing import Any

from .time_utils import get_iso_time


# 管理 MQTT 连接、设备在线状态与批次通知
class MqttBridge:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.host = "127.0.0.1"
        self.port = 1883
        self.connected = False
        self.error: str | None = None
        self.logs: list[dict[str, Any]] = []
        self.online_devices: set[str] = set()
        self.client: Any = None

    # 添加一条 MQTT 消息日志
    def _add_log(self, topic: str, direction: str, message: str, time_text: str | None = None) -> None:
        with self.lock:
            self.logs.insert(0, {"time": time_text or get_iso_time(), "topic": topic, "direction": direction, "message": message})
            del self.logs[200:]

    # 返回 Broker 连接状态
    def get_connection_state(self) -> dict[str, Any]:
        with self.lock:
            return {"host": self.host, "port": self.port, "connected": self.connected, "error": self.error}

    # 返回 Broker 状态与消息日志
    def get_status(self) -> dict[str, Any]:
        with self.lock:
            return {**self.get_connection_state(), "logs": list(self.logs)}

    # 判断设备是否在线
    def is_device_online(self, device_id: str) -> bool:
        with self.lock:
            return device_id in self.online_devices

    # 更新 Broker 地址并重新连接
    def update_config(self, host: str, port: int) -> dict[str, Any]:
        # 校验并保存新的 Broker 配置
        host = host.strip()
        if not host or not 1 <= port <= 65535:
            raise ValueError("请输入有效的 MQTT 主机地址和端口")
        with self.lock:
            self.host = host
            self.port = port

        # 按新配置重新建立连接
        self.connect()
        return self.get_connection_state()

    # 连接 MQTT Broker 并订阅设备状态主题
    def connect(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            with self.lock:
                self.connected = False
                self.error = "Install simulator requirements to enable MQTT"
            return

        # 关闭旧连接后按当前配置建立新客户端
        with self.lock:
            old_client = self.client
            host = self.host
            port = self.port
            self.client = None
        if old_client is not None:
            old_client.loop_stop()
            old_client.disconnect()

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"crowdlens-simulator-{uuid.uuid4().hex[:8]}")

        # 连接成功后订阅设备状态并重置在线集合
        def handle_connect(_client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
            with self.lock:
                self.connected = reason_code == 0
                self.error = None if reason_code == 0 else str(reason_code)
                if reason_code == 0:
                    self.online_devices.clear()
            if reason_code == 0:
                _client.subscribe("crowdlens/v1/devices/+/status", qos=1)
                self._add_log("broker", "system", "Connected and subscribed")

        # Broker 异常断开时更新连接状态
        def handle_disconnect(_client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
            if reason_code != 0:
                with self.lock:
                    self.connected = False
                    self.error = str(reason_code)
                self._add_log("broker", "system", f"Disconnected: {reason_code}")

        # 接收设备在线状态消息
        def handle_message(_client: Any, _userdata: Any, message: Any) -> None:
            received_at = get_iso_time()
            try:
                content = message.payload.decode("utf-8")
                device_status = json.loads(content)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                self._add_log(message.topic, "edge-to-pc", f"Invalid status message: {error}", received_at)
                return
            device_id = str(device_status.get("device_id") or "").strip() if isinstance(device_status, dict) else ""
            status = str(device_status.get("status") or "unknown") if isinstance(device_status, dict) else "unknown"
            if device_id:
                with self.lock:
                    if status == "online":
                        self.online_devices.add(device_id)
                    else:
                        self.online_devices.discard(device_id)
            self._add_log(message.topic, "edge-to-pc", f"{device_id or 'unknown'}: {status}", received_at)

        # 绑定回调并启动网络循环
        client.on_connect = handle_connect
        client.on_disconnect = handle_disconnect
        client.on_message = handle_message
        with self.lock:
            self.client = client
        try:
            client.connect(host, int(port), keepalive=30)
            client.loop_start()
        except OSError as error:
            with self.lock:
                self.connected = False
                self.error = str(error)

    # 向所有绑定设备发布当前批次命令
    def publish_batch_commands(self, batch: dict[str, Any]) -> None:
        # 读取当前客户端连接状态，未连接时跳过通知
        with self.lock:
            client = self.client
            connected = self.connected
        if client is None or not connected:
            return

        # 每个绑定设备只接收其对应视角的批次通知
        for camera in batch.get("cameras", []):
            command = {
                "command_id": str(uuid.uuid4()),
                "command": "capture_batch",
                "batch_id": camera["metadata"]["batch_id"],
                "sequence": camera["metadata"]["sequence"],
                "source_frame_id": camera["metadata"]["source_frame_id"],
                "captured_at": batch["captured_at"],
            }
            topic = f"crowdlens/v1/devices/{camera['device_id']}/commands"
            try:
                result = client.publish(topic, json.dumps(command, separators=(",", ":")), qos=1, retain=False)
            except (OSError, ValueError) as error:
                self._add_log(topic, "pc-to-edge", f"Publish failed: {error}")
                continue
            if result.rc == 0:
                self._add_log(topic, "pc-to-edge", f"Batch {command['batch_id']} notified")

    # 关闭 MQTT 连接
    def close(self) -> None:
        with self.lock:
            client = self.client
            self.client = None
            self.connected = False
        if client is not None:
            client.loop_stop()
            client.disconnect()
