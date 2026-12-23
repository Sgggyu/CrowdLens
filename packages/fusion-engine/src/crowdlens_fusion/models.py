"""融合引擎公共数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any


ALGORITHM_VERSION = "0.1.0"

# 标定参数与地面投影关系
@dataclass
class CalibrationModel:
    image_width: int
    image_height: int
    intrinsic_matrix: list[list[float]]
    distortion_coeffs: list[float]
    rotation_matrix: list[list[float]]
    translation_vector: list[float]
    homography_matrix: list[list[float]] | None = None
    coordinate_unit: str = "m"
    calibration_id: str | None = None

# 场景内的统计区域
@dataclass
class RegionConfig:
    region_id: str
    name: str = ""
    polygon_m: list[tuple[float, float]] = field(default_factory=list)

# 统一地面坐标场景配置
@dataclass
class SceneConfig:
    scene_id: str
    origin_x_m: float
    origin_y_m: float
    width_m: float
    height_m: float
    grid_resolution_m: float = 0.5
    regions: list[RegionConfig] = field(default_factory=list)

# 逻辑相机配置
@dataclass
class CameraConfig:
    camera_id: str
    calibration: CalibrationModel | None = None
    position_m: tuple[float, float, float] | None = None
    pose_deg: tuple[float, float, float] | None = None
    fov_deg: float | None = None

# 单个人体检测框
@dataclass
class BoxObservation:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float

# 单个相机的检测观测
@dataclass
class CameraObservation:
    camera_id: str
    capture_id: str | None = None
    calibration_id: str | None = None
    image_width: int = 0
    image_height: int = 0
    boxes: list[BoxObservation] = field(default_factory=list)

# 跨视角匹配与密度计算选项
@dataclass
class FusionOptions:
    match_distance_m: float = 1.5
    min_confidence: float = 0.20
    gaussian_sigma_m: float = 0.5
    grid_resolution_m: float | None = None

    # 校验融合参数
    def __post_init__(self) -> None:
        if not math.isfinite(self.match_distance_m) or self.match_distance_m < 0:
            raise ValueError("match_distance_m must be finite and non-negative")
        if not math.isfinite(self.min_confidence) or not 0.0 <= self.min_confidence <= 1.0:
            raise ValueError("min_confidence must be finite and between 0 and 1")
        if not math.isfinite(self.gaussian_sigma_m) or self.gaussian_sigma_m <= 0:
            raise ValueError("gaussian_sigma_m must be finite and positive")
        if self.grid_resolution_m is not None and (
            not math.isfinite(self.grid_resolution_m) or self.grid_resolution_m <= 0
        ):
            raise ValueError("grid_resolution_m must be finite and positive")

# 去重后的地面人员位置
@dataclass
class FusedPosition:
    x_m: float
    y_m: float
    confidence: float
    camera_ids: list[str] = field(default_factory=list)
    capture_ids: list[str] = field(default_factory=list)

    # 转换为可序列化字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "x_m": float(self.x_m),
            "y_m": float(self.y_m),
            "confidence": float(self.confidence),
            "camera_ids": list(self.camera_ids),
            "capture_ids": list(self.capture_ids),
        }

# 俯视密度网格
@dataclass
class DensityGrid:
    origin_x_m: float
    origin_y_m: float
    rows: int
    cols: int
    cell_size_m: float
    unit: str = "person/m^2"
    values: list[list[float]] = field(default_factory=list)

    # 转换为可序列化字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "origin_x_m": float(self.origin_x_m),
            "origin_y_m": float(self.origin_y_m),
            "rows": int(self.rows),
            "cols": int(self.cols),
            "cell_size_m": float(self.cell_size_m),
            "unit": self.unit,
            "values": [[float(value) for value in row] for row in self.values],
        }

# 区域人数与平均密度
@dataclass
class RegionStat:
    region_id: str
    name: str
    person_count: int
    area_m2: float
    mean_density_person_per_m2: float

    # 转换为可序列化字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "name": self.name,
            "person_count": int(self.person_count),
            "area_m2": float(self.area_m2),
            "mean_density_person_per_m2": float(self.mean_density_person_per_m2),
        }

# 多视角融合结果
@dataclass
class FusionResult:
    scene_id: str
    person_count: int
    fused_positions: list[FusedPosition]
    density_grid: DensityGrid
    coverage_mask: list[list[bool]]
    region_stats: list[RegionStat]
    metadata: dict[str, Any]
    algorithm_version: str = ALGORITHM_VERSION

    # 转换为纯 JSON 可序列化字典
    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "person_count": int(self.person_count),
            "fused_positions": [position.to_dict() for position in self.fused_positions],
            "density_grid": self.density_grid.to_dict(),
            "coverage_mask": [[bool(value) for value in row] for row in self.coverage_mask],
            "region_stats": [stat.to_dict() for stat in self.region_stats],
            "metadata": _serialize_value(self.metadata),
            "algorithm_version": self.algorithm_version,
        }

# 递归转换结果元数据中的非原生标量
def _serialize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _serialize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_serialize_value(item) for item in value]
    if hasattr(value, "item"):
        return value.item()
    return value
