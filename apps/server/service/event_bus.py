"""应用内实时事件广播。"""

from __future__ import annotations

import asyncio
import threading
from typing import Any


# 向 SSE 订阅者广播业务事件
class EventBus:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue] = set()
        self._lock = threading.Lock()

    # 绑定接收事件的主事件循环
    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    # 注册新的 SSE 订阅队列
    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        with self._lock:
            self._subscribers.add(queue)
        return queue

    # 移除已断开的 SSE 订阅队列
    def unsubscribe(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.discard(queue)

    # 向全部订阅者发布事件
    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
            loop = self._loop
        if not subscribers:
            return
        for queue in subscribers:
            if loop is not None and not loop.is_closed():
                loop.call_soon_threadsafe(self._put_event, queue, event)
            else:
                self._put_event(queue, event)

    # 向单个队列写入事件，队列满时丢弃最旧事件
    def _put_event(self, queue: asyncio.Queue, event: dict[str, Any]) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
                queue.put_nowait(event)
            except asyncio.QueueEmpty:
                pass
