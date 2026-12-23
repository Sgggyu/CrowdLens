"""检测框脚点到地面坐标的投影。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from crowdlens_fusion.calibration.homography import image_pixel_to_ground
from crowdlens_fusion.models import BoxObservation, CameraObservation, CalibrationModel

# 已通过脚点投影的单个检测候选
@dataclass(frozen=True)
class ProjectedPoint:
    camera_id: str
    capture_id: str | None
    x_m: float
    y_m: float
    confidence: float

# 获取人体检测框底边中心脚点
def get_box_footpoint(box: BoxObservation) -> tuple[float, float] | None:
    values = np.asarray([box.x1, box.y1, box.x2, box.y2, box.confidence], dtype=float)
    if not np.isfinite(values).all() or box.x2 <= box.x1 or box.y2 <= box.y1:
        return None
    return (float((box.x1 + box.x2) / 2.0), float(box.y2))

# 将一个检测框脚点投影到地面坐标
def project_box_to_ground(
    box: BoxObservation,
    homography: np.ndarray | list[list[float]],
) -> tuple[float, float] | None:
    footpoint = get_box_footpoint(box)
    if footpoint is None:
        return None
    return image_pixel_to_ground(homography, footpoint)

# 投影一个相机观测中的有效检测框
def project_observation_boxes(
    observation: CameraObservation,
    calibration: CalibrationModel,
    homography: np.ndarray | list[list[float]],
    scene_bounds: tuple[float, float, float, float],
    min_confidence: float,
) -> tuple[list[ProjectedPoint], int, int]:
    origin_x_m, origin_y_m, width_m, height_m = scene_bounds
    points: list[ProjectedPoint] = []
    dropped_outside_count = 0
    excluded_low_confidence_count = 0

    for box in observation.boxes:
        if box.confidence < min_confidence:
            excluded_low_confidence_count += 1
            continue
        ground_point = project_box_to_ground(box, homography)
        if ground_point is None:
            dropped_outside_count += 1
            continue
        x_m, y_m = ground_point
        if not np.isfinite([x_m, y_m]).all():
            dropped_outside_count += 1
            continue
        if not (
            origin_x_m <= x_m <= origin_x_m + width_m
            and origin_y_m <= y_m <= origin_y_m + height_m
        ):
            dropped_outside_count += 1
            continue
        points.append(
            ProjectedPoint(
                camera_id=observation.camera_id,
                capture_id=observation.capture_id,
                x_m=x_m,
                y_m=y_m,
                confidence=float(box.confidence),
            )
        )
    return points, dropped_outside_count, excluded_low_confidence_count
