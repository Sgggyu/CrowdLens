"""CrowdLens 多视角融合主流程。"""

from __future__ import annotations

import math
import time

from crowdlens_fusion.association.matcher import match_projected_points
from crowdlens_fusion.calibration.homography import build_ground_homography
from crowdlens_fusion.density.grid import (
    build_coverage_mask,
    build_density_grid,
    calculate_region_stats,
)
from crowdlens_fusion.errors import CalibrationError, InvalidInputError
from crowdlens_fusion.geometry.projection import ProjectedPoint, project_observation_boxes
from crowdlens_fusion.geometry.roi import calculate_polygon_area
from crowdlens_fusion.models import (
    ALGORITHM_VERSION,
    CameraConfig,
    CameraObservation,
    FusionOptions,
    FusionResult,
    SceneConfig,
)


def _append_warning(warnings: list[str], warning: str) -> None:
    if warning not in warnings:
        warnings.append(warning)

# 融合任意数量的已标定相机观测并生成密度结果
def fuse(
    scene_config: SceneConfig,
    camera_configs: list[CameraConfig],
    observations: list[CameraObservation],
    options: FusionOptions | None = None,
) -> FusionResult:
    started_at = time.perf_counter()
    fusion_options = options or FusionOptions()
    if not observations:
        raise InvalidInputError("observations must not be empty")
    scene_values = (
        scene_config.origin_x_m,
        scene_config.origin_y_m,
        scene_config.width_m,
        scene_config.height_m,
        scene_config.grid_resolution_m,
    )
    if not all(math.isfinite(value) for value in scene_values):
        raise InvalidInputError("scene dimensions must be finite")
    if scene_config.width_m <= 0 or scene_config.height_m <= 0 or scene_config.grid_resolution_m <= 0:
        raise InvalidInputError("scene dimensions and grid resolution must be positive")

    # 以相机 ID 聚合观测，保持同一相机多张图的输入能力
    observations_by_camera: dict[str, list[CameraObservation]] = {}
    for observation in observations:
        observations_by_camera.setdefault(observation.camera_id, []).append(observation)
    configs_by_camera = {config.camera_id: config for config in camera_configs}

    warnings: list[str] = []
    valid_camera_ids: list[str] = []
    invalid_camera_ids: list[str] = []
    calibration_ids: list[str] = []
    projected_points: list[ProjectedPoint] = []
    detection_count = 0
    projected_count = 0
    dropped_outside_count = 0
    excluded_low_confidence_count = 0
    valid_calibration_count = 0

    for camera_id in sorted(observations_by_camera):
        camera_observations = observations_by_camera[camera_id]
        camera_config = configs_by_camera.get(camera_id)
        if camera_config is None:
            invalid_camera_ids.append(camera_id)
            _append_warning(warnings, f"missing camera configuration: {camera_id}")
            continue
        calibration = camera_config.calibration
        if calibration is None:
            invalid_camera_ids.append(camera_id)
            _append_warning(warnings, f"missing calibration: {camera_id}")
            continue

        # 图像尺寸与标定尺寸不一致时整组视角无效
        if any(
            observation.image_width != calibration.image_width
            or observation.image_height != calibration.image_height
            for observation in camera_observations
        ):
            invalid_camera_ids.append(camera_id)
            _append_warning(warnings, f"image size mismatch for camera: {camera_id}")
            continue

        try:
            homography = build_ground_homography(calibration)
        except CalibrationError as error:
            invalid_camera_ids.append(camera_id)
            _append_warning(warnings, f"invalid calibration for {camera_id}: {error}")
            continue

        valid_calibration_count += 1
        valid_camera_ids.append(camera_id)
        if calibration.calibration_id is not None:
            calibration_ids.append(calibration.calibration_id)
        if calibration.distortion_coeffs and any(abs(float(value)) > 1e-12 for value in calibration.distortion_coeffs):
            _append_warning(warnings, f"non-zero distortion ignored for camera: {camera_id}")

        # 合并同一相机的检测框并执行脚点投影
        for observation in camera_observations:
            detection_count += len(observation.boxes)
            points, dropped_count, excluded_count = project_observation_boxes(
                observation,
                calibration,
                homography,
                (
                    scene_config.origin_x_m,
                    scene_config.origin_y_m,
                    scene_config.width_m,
                    scene_config.height_m,
                ),
                fusion_options.min_confidence,
            )
            projected_points.extend(points)
            projected_count += len(points)
            dropped_outside_count += dropped_count
            excluded_low_confidence_count += excluded_count

    # 有观测但全部没有可用标定时必须显式报错
    if valid_calibration_count == 0:
        raise CalibrationError("no valid calibrated camera is available")

    # 覆盖范围使用所有可用标定配置，和本批次是否收到检测结果无关
    coverage_camera_configs: list[CameraConfig] = []
    for camera_config in configs_by_camera.values():
        if camera_config.calibration is None:
            continue
        try:
            build_ground_homography(camera_config.calibration)
        except CalibrationError:
            continue
        coverage_camera_configs.append(camera_config)

    # 跨相机去重并计算有限网格密度
    fused_positions = match_projected_points(projected_points, fusion_options)
    try:
        density_grid = build_density_grid(scene_config, fused_positions, fusion_options)
        cell_size_m = density_grid.cell_size_m
        coverage_mask = build_coverage_mask(scene_config, coverage_camera_configs, cell_size_m)
    except ValueError as error:
        raise InvalidInputError(str(error)) from error

    # 区域面积为零时保留区域记录并返回零密度
    for region in scene_config.regions:
        if calculate_polygon_area(region.polygon_m) <= 0:
            _append_warning(warnings, f"zero-area region: {region.region_id}")
    region_stats = calculate_region_stats(scene_config.regions, fused_positions)

    metadata = {
        "algorithm_version": ALGORITHM_VERSION,
        "scene_id": scene_config.scene_id,
        "options": {
            "match_distance_m": fusion_options.match_distance_m,
            "min_confidence": fusion_options.min_confidence,
            "gaussian_sigma_m": fusion_options.gaussian_sigma_m,
            "grid_resolution_m": fusion_options.grid_resolution_m,
        },
        "valid_camera_ids": sorted(valid_camera_ids),
        "invalid_camera_ids": sorted(invalid_camera_ids),
        "observation_count": len(observations),
        "detection_count": detection_count,
        "projected_count": projected_count,
        "dropped_outside_count": dropped_outside_count,
        "excluded_low_confidence_count": excluded_low_confidence_count,
        "calibration_ids": sorted(set(calibration_ids)),
        "duration_ms": (time.perf_counter() - started_at) * 1000.0,
        "warnings": warnings,
    }
    return FusionResult(
        scene_id=scene_config.scene_id,
        person_count=len(fused_positions),
        fused_positions=fused_positions,
        density_grid=density_grid,
        coverage_mask=coverage_mask,
        region_stats=region_stats,
        metadata=metadata,
        algorithm_version=ALGORITHM_VERSION,
    )

