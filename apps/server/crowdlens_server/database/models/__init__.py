"""导入全部 ORM 模型以注册元数据。"""

from crowdlens_server.database.models.calibration import CameraCalibration
from crowdlens_server.database.models.camera import Camera
from crowdlens_server.database.models.capture import CaptureBatch, CaptureSession, Photo
from crowdlens_server.database.models.detection import DetectionResult
from crowdlens_server.database.models.scene import Scene

__all__ = [
    "Camera",
    "CameraCalibration",
    "CaptureBatch",
    "CaptureSession",
    "DetectionResult",
    "Photo",
    "Scene",
]
