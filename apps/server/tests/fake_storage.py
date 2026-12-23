"""内存对象存储与假检测引擎测试辅助。"""

from __future__ import annotations

import io
from pathlib import Path
from typing import BinaryIO, Iterator

from crowdlens_detection import (
    DetectionBox,
    DetectionContext,
    DetectionResult,
    ImageSize,
    InferenceConfig,
)
from storage.base import ObjectStorageError
from PIL import Image


# 内存对象存储实现，用于不依赖真实 MinIO 的接口测试
class MemoryObjectStorage:
    def __init__(self, bucket: str = "crowdlens-test") -> None:
        self.bucket = bucket
        self.objects: dict[str, bytes] = {}
        self.fail_upload = False

    # 内存存储无需初始化 Bucket
    def ensure_bucket(self) -> None:
        return None

    # 保存文件对象内容到内存
    def put_file(
        self,
        object_key: str,
        file_object: BinaryIO,
        length: int,
        content_type: str = "image/jpeg",
    ) -> None:
        if self.fail_upload:
            raise ObjectStorageError("模拟 MinIO 写入失败")
        file_object.seek(0)
        self.objects[object_key] = file_object.read(length)

    # 按块返回内存对象内容
    def get_object_chunks(self, object_key: str) -> Iterator[bytes]:
        if object_key not in self.objects:
            raise ObjectStorageError(f"对象不存在: {object_key}")
        content = self.objects[object_key]
        for offset in range(0, len(content), 64 * 1024):
            yield content[offset : offset + 64 * 1024]

    # 判断内存对象是否存在
    def object_exists(self, object_key: str) -> bool:
        return object_key in self.objects

    # 删除内存对象
    def delete_object(self, object_key: str) -> None:
        self.objects.pop(object_key, None)

    # 生成假预签名地址
    def create_presigned_url(self, object_key: str, expires_seconds: int) -> str:
        return f"http://minio.test/{self.bucket}/{object_key}?expires={expires_seconds}"

    # 内存对象存储无需关闭连接
    def close(self) -> None:
        return None


# 假检测引擎，记录推理次数并返回固定或按相机配置的检测框
class FakeDetectionEngine:
    def __init__(self, fail: bool = False, boxes_by_camera: dict[str, list[dict]] | None = None) -> None:
        self.config = InferenceConfig()
        self.model_version = "fake-yolov8n:test"
        self.fail = fail
        self.boxes_by_camera = boxes_by_camera or {}
        self.detect_calls = 0

    # 按实际图片尺寸与相机配置构造检测框
    def detect(self, image_path: Path, context: DetectionContext | None = None) -> DetectionResult:
        self.detect_calls += 1
        if self.fail:
            raise RuntimeError("模拟推理失败")
        with Image.open(image_path) as image_file:
            width, height = image_file.size
        camera_id = context.camera_id if context is not None else None
        configured_boxes = self.boxes_by_camera.get(camera_id) if camera_id else None
        if configured_boxes is not None:
            boxes = [DetectionBox(**box) for box in configured_boxes]
        else:
            boxes = [
                DetectionBox(
                    x1=width * 0.1,
                    y1=height * 0.1,
                    x2=width * 0.5,
                    y2=height * 0.8,
                    confidence=0.91,
                )
            ]
        from crowdlens_detection.models import create_inference_config_hash

        return DetectionResult(
            capture_id=context.capture_id if context else None,
            camera_id=context.camera_id if context else None,
            image_size=ImageSize(width=width, height=height),
            boxes=boxes,
            person_count=len(boxes),
            model_version=self.model_version,
            inference_config=self.config.to_dict(),
            config_hash=create_inference_config_hash(self.config),
            inference_ms=3.5,
        )
