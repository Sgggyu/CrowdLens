"""独立人员检测引擎。"""

from crowdlens_detection.engine import DEFAULT_WEIGHTS_PATH, DetectionEngine
from crowdlens_detection.errors import InvalidImageError, ModelLoadError
from crowdlens_detection.models import (
    DetectionBox,
    DetectionContext,
    DetectionResult,
    ImageSize,
    InferenceConfig,
)

__all__ = [
    "DEFAULT_WEIGHTS_PATH",
    "DetectionBox",
    "DetectionContext",
    "DetectionEngine",
    "DetectionResult",
    "ImageSize",
    "InferenceConfig",
    "InvalidImageError",
    "ModelLoadError",
]
