"""导入全部 ORM 模型以注册元数据。"""

from database.models.calibration import CameraCalibration
from database.models.camera import Camera
from database.models.capture import CaptureBatch, CaptureSession, Photo
from database.models.detection import DetectionResult
from database.models.fusion import Alarm, FusionResult
from database.models.scene import Scene

__all__ = [
    "Camera",
    "CameraCalibration",
    "CaptureBatch",
    "CaptureSession",
    "Alarm",
    "DetectionResult",
    "FusionResult",
    "Photo",
    "Scene",
]
