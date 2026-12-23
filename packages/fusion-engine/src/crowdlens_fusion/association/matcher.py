"""跨视角地面候选点的确定性匹配。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from crowdlens_fusion.geometry.projection import ProjectedPoint
from crowdlens_fusion.models import FusedPosition, FusionOptions

# 维护一个跨视角人员簇
@dataclass
class _PositionCluster:
    weighted_x: float
    weighted_y: float
    weight_sum: float
    confidence: float
    camera_ids: list[str] = field(default_factory=list)
    capture_ids: list[str] = field(default_factory=list)

    # 返回簇的当前加权中心
    def get_center(self) -> tuple[float, float]:
        return self.weighted_x / self.weight_sum, self.weighted_y / self.weight_sum

    # 将新的相机观测加入簇
    def add_point(self, point: ProjectedPoint) -> None:
        weight = max(float(point.confidence), 1e-9)
        self.weighted_x += point.x_m * weight
        self.weighted_y += point.y_m * weight
        self.weight_sum += weight
        self.confidence = max(self.confidence, float(point.confidence))
        if point.camera_id not in self.camera_ids:
            self.camera_ids.append(point.camera_id)
        if point.capture_id is not None and point.capture_id not in self.capture_ids:
            self.capture_ids.append(point.capture_id)

    # 转换为输出位置
    def to_position(self) -> FusedPosition:
        x_m, y_m = self.get_center()
        return FusedPosition(
            x_m=x_m,
            y_m=y_m,
            confidence=self.confidence,
            camera_ids=sorted(self.camera_ids),
            capture_ids=sorted(self.capture_ids),
        )

# 按相机和检测置信度建立确定性顺序
def _sort_projected_points(points: list[ProjectedPoint]) -> list[ProjectedPoint]:
    return sorted(
        points,
        key=lambda point: (
            point.camera_id,
            -point.confidence,
            point.x_m,
            point.y_m,
            point.capture_id or "",
        ),
    )

# 使用匈牙利算法按相机逐组匹配地面候选点
def match_projected_points(
    projected_points: list[ProjectedPoint],
    options: FusionOptions,
) -> list[FusedPosition]:
    sorted_points = _sort_projected_points(projected_points)
    grouped_points: dict[str, list[ProjectedPoint]] = {}
    for point in sorted_points:
        grouped_points.setdefault(point.camera_id, []).append(point)

    clusters: list[_PositionCluster] = []
    for camera_id in sorted(grouped_points):
        camera_points = sorted(
            grouped_points[camera_id],
            key=lambda point: (-point.confidence, point.x_m, point.y_m, point.capture_id or ""),
        )
        if not clusters:
            for point in camera_points:
                clusters.append(
                    _PositionCluster(
                        weighted_x=point.x_m * max(point.confidence, 1e-9),
                        weighted_y=point.y_m * max(point.confidence, 1e-9),
                        weight_sum=max(point.confidence, 1e-9),
                        confidence=point.confidence,
                        camera_ids=[point.camera_id],
                        capture_ids=[point.capture_id] if point.capture_id is not None else [],
                    )
                )
            continue

        # 同一相机不能匹配已有同相机簇，防止相邻人员被合并
        cost_matrix = np.full((len(camera_points), len(clusters)), 1e12, dtype=float)
        for point_index, point in enumerate(camera_points):
            for cluster_index, cluster in enumerate(clusters):
                if camera_id in cluster.camera_ids:
                    continue
                center_x, center_y = cluster.get_center()
                cost_matrix[point_index, cluster_index] = np.hypot(
                    point.x_m - center_x,
                    point.y_m - center_y,
                )

        matched_point_indexes: set[int] = set()
        if cost_matrix.size:
            row_indexes, column_indexes = linear_sum_assignment(cost_matrix)
            for point_index, cluster_index in zip(row_indexes, column_indexes):
                distance_m = cost_matrix[point_index, cluster_index]
                if distance_m <= options.match_distance_m:
                    clusters[cluster_index].add_point(camera_points[point_index])
                    matched_point_indexes.add(int(point_index))

        # 未匹配候选建立独立簇，避免传递式合并
        for point_index, point in enumerate(camera_points):
            if point_index in matched_point_indexes:
                continue
            weight = max(point.confidence, 1e-9)
            clusters.append(
                _PositionCluster(
                    weighted_x=point.x_m * weight,
                    weighted_y=point.y_m * weight,
                    weight_sum=weight,
                    confidence=point.confidence,
                    camera_ids=[point.camera_id],
                    capture_ids=[point.capture_id] if point.capture_id is not None else [],
                )
            )

    positions = [cluster.to_position() for cluster in clusters]
    positions.sort(key=lambda position: (position.x_m, position.y_m, position.camera_ids))
    return positions
