from __future__ import annotations

import pytest

from crowdlens_fusion.density.grid import build_coverage_mask, build_density_grid, calculate_region_stats
from crowdlens_fusion.models import CalibrationModel, CameraConfig, FusedPosition, FusionOptions, RegionConfig


def test_density_grid_shape_and_unit(scene):
    grid = build_density_grid(scene, [], FusionOptions(grid_resolution_m=2.0))
    assert (grid.rows, grid.cols) == (5, 5)
    assert grid.origin_x_m == 0
    assert grid.origin_y_m == 0
    assert grid.cell_size_m == 2.0
    assert grid.unit == "person/m^2"


def test_density_grid_integral_is_person_count(scene):
    positions = [FusedPosition(0.1, 0.1, 0.9), FusedPosition(9.9, 9.9, 0.8), FusedPosition(5.0, 5.0, 0.7)]
    grid = build_density_grid(scene, positions, FusionOptions())
    integral = sum(sum(row) for row in grid.values) * grid.cell_size_m**2
    assert integral == pytest.approx(3.0, abs=1e-9)


def test_normal_coverage_mask_is_filled(scene):
    calibration = CalibrationModel(10, 10, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    mask = build_coverage_mask(scene, [CameraConfig("A", calibration)])
    assert all(all(row) for row in mask)


def test_degenerate_coverage_falls_back_to_full_scene(scene):
    calibration = CalibrationModel(10, 10, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1], [[0,0,1],[0,1,0],[1,0,0]])
    mask = build_coverage_mask(scene, [CameraConfig("A", calibration)])
    assert all(all(row) for row in mask)


def test_region_stats_count_points_in_overlap():
    regions = [RegionConfig("A", polygon_m=[(0, 0), (2, 0), (2, 2), (0, 2)]), RegionConfig("B", polygon_m=[(1, 1), (3, 1), (3, 3), (1, 3)])]
    positions = [FusedPosition(1.5, 1.5, 1.0)]
    stats = calculate_region_stats(regions, positions)
    assert [stat.person_count for stat in stats] == [1, 1]
