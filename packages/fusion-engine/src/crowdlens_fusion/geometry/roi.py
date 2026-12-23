"""场景边界与多边形几何计算。"""

from __future__ import annotations

import math

import numpy as np

# 计算多边形面积
def calculate_polygon_area(polygon: list[tuple[float, float]]) -> float:
    if len(polygon) < 3:
        return 0.0
    coordinates = np.asarray(polygon, dtype=float)
    if coordinates.ndim != 2 or coordinates.shape[1] != 2 or not np.isfinite(coordinates).all():
        return 0.0
    return abs(
        float(
            np.sum(coordinates[:, 0] * np.roll(coordinates[:, 1], -1))
            - np.sum(coordinates[:, 1] * np.roll(coordinates[:, 0], -1))
        )
        / 2.0
    )

# 判断点是否位于多边形内
def is_point_in_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    if len(polygon) < 3:
        return False
    x, y = point
    inside = False
    for index in range(len(polygon)):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % len(polygon)]

        # 边界点按包含处理，避免区域边缘人数丢失
        cross_product = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if abs(cross_product) <= 1e-9 and min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9 and min(y1, y2) - 1e-9 <= y <= max(y1, y2) + 1e-9:
            return True

        intersects = (y1 > y) != (y2 > y)
        if intersects:
            crossing_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing_x:
                inside = not inside
    return inside

# 判断点是否位于场景边界内
def is_point_in_scene(
    point: tuple[float, float],
    origin_x_m: float,
    origin_y_m: float,
    width_m: float,
    height_m: float,
) -> bool:
    return (
        origin_x_m <= point[0] <= origin_x_m + width_m
        and origin_y_m <= point[1] <= origin_y_m + height_m
    )

# 判断多边形是否具有有效面积
def is_valid_polygon(polygon: list[tuple[float, float]]) -> bool:
    return len(polygon) >= 3 and math.isfinite(calculate_polygon_area(polygon)) and calculate_polygon_area(polygon) > 1e-12
