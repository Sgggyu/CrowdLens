"""独立 YOLOv8n 人体检测引擎。"""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

from crowdlens_detection.errors import ModelLoadError
from crowdlens_detection.image_input import ImageInput, load_image_array
from crowdlens_detection.models import (
    PERSON_CLASS_ID,
    DetectionBox,
    DetectionContext,
    DetectionResult,
    ImageSize,
    InferenceConfig,
    create_inference_config_hash,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WEIGHTS_PATH = PACKAGE_ROOT / "weights" / "yolov8n.pt"
WEIGHTS_PATH_ENV_NAME = "CROWDLENS_YOLO_WEIGHTS"


# 为只读或受限环境设置 Ultralytics 与 Matplotlib 可写缓存目录
def configure_ultralytics_environment() -> None:
    config_dir = Path(
        os.environ.setdefault(
            "YOLO_CONFIG_DIR",
            str(Path(tempfile.gettempdir()) / "crowdlens-yolo-config"),
        )
    )
    matplotlib_dir = Path(
        os.environ.setdefault(
            "MPLCONFIGDIR",
            str(Path(tempfile.gettempdir()) / "crowdlens-matplotlib"),
        )
    )
    config_dir.mkdir(parents=True, exist_ok=True)
    matplotlib_dir.mkdir(parents=True, exist_ok=True)


# 计算权重文件 SHA-256 校验值
def get_weight_file_sha256(weights_path: Path) -> str:
    digest = hashlib.sha256()
    with weights_path.open("rb") as weight_file:
        while True:
            block = weight_file.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


# 加载 YOLO 模型对象（独立函数便于测试初始化次数）
def load_yolo_model(weights_path: Path):
    configure_ultralytics_environment()
    try:
        from ultralytics import YOLO
    except ImportError as error:
        raise ModelLoadError(
            "缺少 ultralytics 依赖，请按 README 安装检测引擎依赖"
        ) from error

    try:
        return YOLO(str(weights_path))
    except Exception as error:
        raise ModelLoadError(f"无法加载 YOLO 权重: {weights_path}: {error}") from error


# 管理可复用的 YOLOv8n 人体检测模型与推理流程
class DetectionEngine:
    def __init__(
        self,
        model_path: str | Path | None = None,
        config: InferenceConfig | None = None,
    ) -> None:
        self.config = config or InferenceConfig()
        self.weights_path = self._resolve_weights_path(model_path)
        if not self.weights_path.is_file():
            raise ModelLoadError(
                f"模型权重不存在: {self.weights_path}；请按 README 下载 yolov8n.pt，"
                f"或通过 model_path / 环境变量 {WEIGHTS_PATH_ENV_NAME} 指定权重路径"
            )

        # 权重哈希用于追溯实际模型版本，记录后初始化一次模型并全局复用
        self.model_version = (
            f"{self.weights_path.name}:sha256:"
            f"{get_weight_file_sha256(self.weights_path)}"
        )
        self._inference_lock = threading.Lock()
        self._model = load_yolo_model(self.weights_path)

    # 解析显式参数、环境变量或包内默认权重路径
    def _resolve_weights_path(self, model_path: str | Path | None) -> Path:
        if model_path is not None:
            return Path(model_path).expanduser().resolve()
        environment_path = os.environ.get(WEIGHTS_PATH_ENV_NAME)
        if environment_path:
            return Path(environment_path).expanduser().resolve()
        return DEFAULT_WEIGHTS_PATH

    # 检测单张图片并返回原始像素坐标下的标准化结果
    def detect(
        self,
        image: ImageInput,
        context: DetectionContext | None = None,
    ) -> DetectionResult:
        detection_context = context or DetectionContext()
        image_array = load_image_array(image)
        height, width = image_array.shape[:2]

        # 同一 Engine 实例共享模型，并通过互斥锁串行化推理保证并发安全
        with self._inference_lock:
            started_at = time.perf_counter()
            predictions = self._model.predict(
                source=image_array,
                conf=self.config.confidence,
                iou=self.config.iou,
                imgsz=self.config.imgsz,
                max_det=self.config.max_det,
                classes=[PERSON_CLASS_ID],
                agnostic_nms=self.config.agnostic_nms,
                device=self.config.device,
                verbose=False,
            )
            inference_ms = (time.perf_counter() - started_at) * 1000.0
            boxes = self._extract_boxes(predictions[0], width, height)
            del predictions

        return DetectionResult(
            capture_id=detection_context.capture_id,
            camera_id=detection_context.camera_id,
            image_size=ImageSize(width=width, height=height),
            boxes=boxes,
            person_count=len(boxes),
            model_version=self.model_version,
            inference_config=self.config.to_dict(),
            config_hash=create_inference_config_hash(self.config),
            inference_ms=inference_ms,
        )

    # 从 Ultralytics 预测结果中提取原图像素坐标人体框
    def _extract_boxes(self, prediction, width: int, height: int) -> list[DetectionBox]:
        # 确认 Ultralytics 输出坐标已还原到原始图像尺寸
        provided_shape = getattr(prediction, "orig_shape", None)
        if provided_shape is not None and tuple(provided_shape) != (height, width):
            raise RuntimeError(
                f"检测输出尺寸与原始图像不一致: {tuple(provided_shape)} != {(height, width)}"
            )

        prediction_boxes = prediction.boxes
        if prediction_boxes is None or len(prediction_boxes) == 0:
            return []

        xyxy_values = prediction_boxes.xyxy.detach().cpu().numpy()
        confidence_values = prediction_boxes.conf.detach().cpu().numpy()

        # 将浮点框裁剪到原图范围并过滤退化框
        extracted_boxes: list[DetectionBox] = []
        for xyxy, confidence in zip(xyxy_values, confidence_values):
            x1 = max(0.0, min(float(width), float(xyxy[0])))
            y1 = max(0.0, min(float(height), float(xyxy[1])))
            x2 = max(0.0, min(float(width), float(xyxy[2])))
            y2 = max(0.0, min(float(height), float(xyxy[3])))
            confidence_value = float(confidence)
            if not np.isfinite([x1, y1, x2, y2, confidence_value]).all():
                continue
            if x2 <= x1 or y2 <= y1:
                continue
            extracted_boxes.append(
                DetectionBox(
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    confidence=confidence_value,
                )
            )

        extracted_boxes.sort(key=lambda box: box.confidence, reverse=True)
        return extracted_boxes

    # 逐项执行检测并以生成器惰性返回结果，避免批量加载图像
    def detect_batch(
        self,
        items: Iterable[tuple[ImageInput, DetectionContext | None]],
    ) -> Iterator[DetectionResult]:
        for image, context in items:
            yield self.detect(image, context)
