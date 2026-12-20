"""检测框、推理配置与标准化检测结果数据模型。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

PERSON_CLASS_ID = 0


# 标准化的人体检测框（原图像素坐标 xyxy 与置信度）
@dataclass(frozen=True)
class DetectionBox:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float

    # 转换为数据库 JSON 使用的字典结构
    def to_dict(self) -> dict[str, float]:
        return {
            "x1": self.x1,
            "y1": self.y1,
            "x2": self.x2,
            "y2": self.y2,
            "confidence": self.confidence,
        }


# 原始图像像素尺寸
@dataclass(frozen=True)
class ImageSize:
    width: int
    height: int

    # 转换为标准化字典结构
    def to_dict(self) -> dict[str, int]:
        return {"width": self.width, "height": self.height}


# 单次检测调用携带的可选业务上下文
@dataclass(frozen=True)
class DetectionContext:
    capture_id: str | None = None
    camera_id: str | None = None


# 单张图片的人员检测推理配置
@dataclass(frozen=True)
class InferenceConfig:
    confidence: float = 0.40
    iou: float = 0.45
    imgsz: int = 640
    max_det: int = 300
    agnostic_nms: bool = False
    device: str = "cpu"

    # 校验推理参数范围
    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if not 0.0 <= self.iou <= 1.0:
            raise ValueError("iou must be between 0 and 1")
        if self.imgsz <= 0:
            raise ValueError("imgsz must be positive")
        if self.max_det <= 0:
            raise ValueError("max_det must be positive")
        if not self.device:
            raise ValueError("device must not be empty")

    # 转换为可写入数据库的推理配置字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "confidence": self.confidence,
            "iou": self.iou,
            "imgsz": self.imgsz,
            "max_det": self.max_det,
            "classes": [PERSON_CLASS_ID],
            "agnostic_nms": self.agnostic_nms,
            "device": self.device,
        }


# 使用确定性 JSON 序列化计算推理配置摘要
def create_inference_config_hash(config: InferenceConfig) -> str:
    serialized = json.dumps(
        config.to_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# 标准化的人员检测结果
@dataclass(frozen=True)
class DetectionResult:
    capture_id: str | None
    camera_id: str | None
    image_size: ImageSize
    boxes: list[DetectionBox]
    person_count: int
    model_version: str
    inference_config: dict[str, Any]
    config_hash: str
    inference_ms: float

    # 校验人数与检测框数量一致
    def __post_init__(self) -> None:
        if self.person_count != len(self.boxes):
            raise ValueError("person_count must equal number of boxes")
        if self.inference_ms < 0:
            raise ValueError("inference_ms must not be negative")

    # 转换为标准化 DetectionResult JSON 字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "capture_id": self.capture_id,
            "camera_id": self.camera_id,
            "image_size": self.image_size.to_dict(),
            "boxes": [box.to_dict() for box in self.boxes],
            "person_count": self.person_count,
            "model_version": self.model_version,
            "inference_config": dict(self.inference_config),
            "config_hash": self.config_hash,
            "inference_ms": self.inference_ms,
        }
