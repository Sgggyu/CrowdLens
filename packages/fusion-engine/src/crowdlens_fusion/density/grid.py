"""俯视密度网格、覆盖范围和区域统计。"""

from __future__ import annotations

import math
from typing import Iterable

import cv2
import numpy as np

from crowdlens_fusion.calibration.homography import build_ground_homography, project_pixels_to_ground
from crowdlens_fusion.geometry.roi import calculate_polygon_area, is_point_in_polygon
from crowdlens_fusion.models import (
    CameraConfig,
    DensityGrid,
    FusedPosition,
    FusionOptions,
    RegionConfig,
    RegionStat,
    SceneConfig,
)

# 计算密度网格行列数
def get_grid_shape(scene_config: SceneConfig, cell_size_m: float) -> tuple[int, int]:
    if scene_config.width_m <= 0 or scene_config.height_m <= 0:
        raise ValueError("scene dimensions must be positive")
    if cell_size_m <= 0 or not math.isfinite(cell_size_m):
        raise ValueError("grid cell size must be positive and finite")
    rows = int(round(scene_config.height_m / cell_size_m))
    cols = int(round(scene_config.width_m / cell_size_m))
    if rows <= 0 or cols <= 0:
        raise ValueError("grid must contain at least one cell")
    return rows, cols

# 按边界截断并归一化高斯核，保证每个人贡献一个完整人数
def build_density_grid(
    scene_config: SceneConfig,
    fused_positions: list[FusedPosition],
    options: FusionOptions,
) -> DensityGrid:
    cell_size_m = options.grid_resolution_m if options.grid_resolution_m is not None else scene_config.grid_resolution_m
    rows, cols = get_grid_shape(scene_config, cell_size_m)
    sigma_m = options.gaussian_sigma_m
    if sigma_m <= 0 or not math.isfinite(sigma_m):
        raise ValueError("gaussian_sigma_m must be positive and finite")

    y_centers = scene_config.origin_y_m + (np.arange(rows, dtype=float) + 0.5) * cell_size_m
    x_centers = scene_config.origin_x_m + (np.arange(cols, dtype=float) + 0.5) * cell_size_m
    x_grid, y_grid = np.meshgrid(x_centers, y_centers)
    values = np.zeros((rows, cols), dtype=float)

    for position in fused_positions:
        squared_distance = (x_grid - position.x_m) ** 2 + (y_grid - position.y_m) ** 2
        weights = np.exp(-0.5 * squared_distance / (sigma_m * sigma_m))
        weight_sum = float(weights.sum())
        if weight_sum <= 0 or not math.isfinite(weight_sum):
            nearest_col = int(np.clip(round((position.x_m - scene_config.origin_x_m) / cell_size_m - 0.5), 0, cols - 1))
            nearest_row = int(np.clip(round((position.y_m - scene_config.origin_y_m) / cell_size_m - 0.5), 0, rows - 1))
            weights = np.zeros((rows, cols), dtype=float)
            weights[nearest_row, nearest_col] = 1.0
            weight_sum = 1.0
        values += weights / weight_sum

    values /= cell_size_m * cell_size_m
    return DensityGrid(
        origin_x_m=scene_config.origin_x_m,
        origin_y_m=scene_config.origin_y_m,
        rows=rows,
        cols=cols,
        cell_size_m=cell_size_m,
        values=values.tolist(),
    )

# 判断投影后的覆盖多边形是否退化
def _is_degenerate_polygon(polygon: list[tuple[float, float]]) -> bool:
    if len(polygon) < 3:
        return True
    array = np.asarray(polygon, dtype=float)
    if array.shape != (len(polygon), 2) or not np.isfinite(array).all():
        return True
    return calculate_polygon_area(polygon) <= 1e-9

# 根据有效相机图像四角计算场景覆盖掩码
def build_coverage_mask(
    scene_config: SceneConfig,
    camera_configs: Iterable[CameraConfig],
    cell_size_m: float | None = None,
) -> list[list[bool]]:
    cell_size_m = scene_config.grid_resolution_m if cell_size_m is None else cell_size_m
    rows, cols = get_grid_shape(scene_config, cell_size_m)
    mask = np.zeros((rows, cols), dtype=bool)
    x_centers = scene_config.origin_x_m + (np.arange(cols, dtype=float) + 0.5) * cell_size_m
    y_centers = scene_config.origin_y_m + (np.arange(rows, dtype=float) + 0.5) * cell_size_m

    for camera_config in camera_configs:
        calibration = camera_config.calibration
        if calibration is None:
            continue
        try:
            homography = build_ground_homography(calibration)
            corners = [
                (0.0, 0.0),
                (float(calibration.image_width), 0.0),
                (float(calibration.image_width), float(calibration.image_height)),
                (0.0, float(calibration.image_height)),
            ]
            projected_corners = project_pixels_to_ground(homography, corners)
        except Exception:
            projected_corners = [None, None, None, None]

        if any(corner is None for corner in projected_corners):
            mask[:, :] = True
            continue
        polygon = [corner for corner in projected_corners if corner is not None]
        if _is_degenerate_polygon(polygon):
            mask[:, :] = True
            continue

        # 凸包去除角点顺序异常造成的自交
        polygon_array = cv2.convexHull(np.asarray(polygon, dtype=np.float32)).reshape(-1, 2)
        if len(polygon_array) < 3 or abs(cv2.contourArea(polygon_array)) <= 1e-9:
            mask[:, :] = True
            continue
        for row, y_m in enumerate(y_centers):
            for col, x_m in enumerate(x_centers):
                if cv2.pointPolygonTest(polygon_array, (float(x_m), float(y_m)), False) >= 0:
                    mask[row, col] = True
    return mask.tolist()

# 统计融合位置在各区域内的人数和平均密度
def calculate_region_stats(
    regions: list[RegionConfig],
    fused_positions: list[FusedPosition],
) -> list[RegionStat]:
    region_stats: list[RegionStat] = []
    for region in regions:
        area_m2 = calculate_polygon_area(region.polygon_m)
        person_count = sum(
            is_point_in_polygon((position.x_m, position.y_m), region.polygon_m)
            for position in fused_positions
        )
        mean_density = person_count / area_m2 if area_m2 > 0 else 0.0
        region_stats.append(
            RegionStat(
                region_id=region.region_id,
                name=region.name,
                person_count=int(person_count),
                area_m2=float(area_m2),
                mean_density_person_per_m2=float(mean_density),
            )
        )
    return region_stats
