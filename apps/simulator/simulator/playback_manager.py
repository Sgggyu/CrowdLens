"""管理 Simulator 的同步帧位置、发布间隔与自动发布调度。"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, Callable

from .config import DEFAULT_INTERVAL_MS, MAX_INTERVAL_MS, MIN_INTERVAL_MS
from .dataset_manager import DatasetManager
from .time_utils import get_iso_time


# 管理当前同步帧与自动发布调度
class PlaybackManager:
    def __init__(self, dataset_manager: DatasetManager, publish_batch: Callable[[dict[str, Any]], None]) -> None:
        self.dataset_manager = dataset_manager
        self.publish_batch = publish_batch
        self.lock = threading.RLock()
        self.playing = False
        self.interval_ms = DEFAULT_INTERVAL_MS
        self.frame_index = 0
        self.last_advanced_at: str | None = None
        self._last_publish_monotonic = 0.0

    # 返回当前同步批次的图像描述与源侧元数据
    def get_current_batch(self) -> dict[str, Any]:
        with self.lock:
            # 获取当前帧编号并生成发布事件时间
            frame_ids = self.dataset_manager.get_frame_ids()
            if not frame_ids:
                raise ValueError("请先添加包含图片的视角条目")
            frame_id = frame_ids[self.frame_index % len(frame_ids)]
            if self.last_advanced_at is None:
                self.last_advanced_at = get_iso_time()
            sequence = int(frame_id) if frame_id.isdigit() else self.frame_index
            return self.dataset_manager.create_batch(frame_id, sequence, self.last_advanced_at, self.frame_index)

    # 返回自动发布与当前帧状态
    def get_playback_status(self) -> dict[str, Any]:
        with self.lock:
            frame_ids = self.dataset_manager.get_frame_ids()
            current_frame_id = frame_ids[self.frame_index % len(frame_ids)] if frame_ids else None
            return {
                "playing": self.playing,
                "interval_ms": self.interval_ms,
                "frame_index": self.frame_index,
                "current_frame_id": current_frame_id,
            }

    # 启动自动发布同步帧
    def start_playback(self) -> None:
        with self.lock:
            if not self.dataset_manager.get_frame_ids():
                raise ValueError("请先添加包含图片的视角条目")
            # 记录启动时刻，避免开启后立即发布第一帧
            self.playing = True
            self._last_publish_monotonic = time.monotonic()

    # 暂停自动发布同步帧
    def pause_playback(self) -> None:
        with self.lock:
            self.playing = False

    # 推进或回退同步帧并通知所有绑定设备
    def advance_frame(self, step: int) -> dict[str, Any]:
        with self.lock:
            # 推进或回退帧位置并生成新批次
            frame_ids = self.dataset_manager.get_frame_ids()
            if not frame_ids:
                raise ValueError("请先添加包含图片的视角条目")
            self.frame_index = (self.frame_index + step) % len(frame_ids)
            self.last_advanced_at = get_iso_time()
            batch = self.get_current_batch()

        # 在锁外发送当前批次的设备通知
        self.publish_batch(batch)
        return batch

    # 更新自动发布间隔
    def update_interval(self, interval_ms: int) -> int:
        if not MIN_INTERVAL_MS <= interval_ms <= MAX_INTERVAL_MS:
            raise ValueError(f"发布间隔必须在 {MIN_INTERVAL_MS} 到 {MAX_INTERVAL_MS} 毫秒之间")
        with self.lock:
            self.interval_ms = interval_ms
        return interval_ms

    # 重置同步帧位置并停止自动发布
    def reset_playback(self) -> None:
        with self.lock:
            self.playing = False
            self.frame_index = 0
            self.last_advanced_at = None
            self._last_publish_monotonic = 0.0

    # 按发布间隔自动推进并发布同步帧
    async def run_scheduler(self) -> None:
        while True:
            await asyncio.sleep(0.1)

            # 按当前发布间隔判断是否到达下一次发布时刻
            should_publish = False
            with self.lock:
                elapsed_seconds = time.monotonic() - self._last_publish_monotonic
                if self.playing and elapsed_seconds >= self.interval_ms / 1000:
                    self._last_publish_monotonic = time.monotonic()
                    should_publish = True
            if not should_publish:
                continue

            # 自动推进并发布下一帧；数据集被清空时停止自动发布
            try:
                self.advance_frame(1)
            except ValueError:
                with self.lock:
                    self.playing = False
