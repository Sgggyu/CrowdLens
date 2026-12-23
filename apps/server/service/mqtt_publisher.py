"""融合与告警结果的 MQTT 轻量通知发布。"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from typing import Any

LOGGER = logging.getLogger("server.mqtt")


# 管理服务端 MQTT 连接与结果主题发布
class MqttPublisher:
    def __init__(
        self,
        enabled: bool,
        host: str,
        port: int,
        topic_prefix: str = "crowdlens/v1",
    ) -> None:
        self.enabled = enabled
        self.host = host
        self.port = port
        self.topic_prefix = topic_prefix.rstrip("/")
        self._client = None
        self._lock = threading.Lock()

    # 建立 MQTT 后台连接，失败时仅记录告警不阻塞业务
    def connect(self) -> None:
        if not self.enabled:
            return
        try:
            import paho.mqtt.client as mqtt
        except ImportError as error:
            LOGGER.warning("MQTT 客户端依赖缺失，结果通知停用: %s", error)
            self.enabled = False
            return
        with self._lock:
            if self._client is not None:
                return
            client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=f"crowdlens-server-{uuid.uuid4().hex[:8]}",
                protocol=mqtt.MQTTv311,
            )
            try:
                client.connect_async(self.host, self.port, keepalive=30)
                client.loop_start()
            except Exception as error:  # noqa: BLE001
                LOGGER.warning("MQTT 连接启动失败 %s:%d error=%s", self.host, self.port, error)
                return
            self._client = client
            LOGGER.info("MQTT 结果通知已启动 broker=%s:%d prefix=%s", self.host, self.port, self.topic_prefix)

    # 发布 JSON 业务事件到指定子主题
    def publish_event(self, topic_suffix: str, payload: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        with self._lock:
            client = self._client
        if client is None:
            return False
        topic = f"{self.topic_prefix}/{topic_suffix.lstrip('/')}"
        try:
            result = client.publish(topic, json.dumps(payload, ensure_ascii=False), qos=1)
            return int(result.rc) == 0
        except Exception as error:  # noqa: BLE001
            LOGGER.warning("MQTT 发布失败 topic=%s error=%s", topic, error)
            return False

    # 关闭 MQTT 后台连接
    def close(self) -> None:
        with self._lock:
            client = self._client
            self._client = None
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:  # noqa: BLE001
                pass
