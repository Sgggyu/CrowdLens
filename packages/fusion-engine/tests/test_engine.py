from __future__ import annotations

import json

import pytest

from crowdlens_fusion import fuse
from crowdlens_fusion.errors import CalibrationError, InvalidInputError
from crowdlens_fusion.models import (
    BoxObservation,
    CameraConfig,
    CameraObservation,
    CalibrationModel,
    FusionOptions,
    RegionConfig,
)


def create_observation(camera_id: str, boxes: list[BoxObservation], capture_id: str | None = None, width: int = 100) -> CameraObservation:
    return CameraObservation(
        camera_id=camera_id,
        capture_id=capture_id or f"CAP_{camera_id}",
        image_width=width,
        image_height=100,
        boxes=boxes,
    )


def test_two_views_duplicate_detection_is_deduplicated(scene):
    cameras = [CameraConfig(camera_id="A", calibration=CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])), CameraConfig(camera_id="B", calibration=CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1]))]
    observations = [
        create_observation("A", [BoxObservation(1, 1, 3, 4, 0.9)]),
        create_observation("B", [BoxObservation(1.2, 1, 2.8, 4.1, 0.8)]),
    ]
    result = fuse(scene, cameras, observations, FusionOptions(match_distance_m=0.5))
    assert result.person_count == 1
    assert result.fused_positions[0].camera_ids == ["A", "B"]


def test_same_camera_adjacent_people_are_not_merged(scene):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    observation = create_observation("A", [BoxObservation(1, 1, 2, 4, 0.9), BoxObservation(2.1, 1, 3.1, 4, 0.8)])
    result = fuse(scene, [CameraConfig("A", calibration)], [observation], FusionOptions(match_distance_m=2.0))
    assert result.person_count == 2


def test_input_order_does_not_change_result(scene):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    cameras = [CameraConfig("A", calibration), CameraConfig("B", calibration)]
    observations = [
        create_observation("B", [BoxObservation(8, 1, 9, 4, 0.7)], "B1"),
        create_observation("A", [BoxObservation(2, 1, 3, 4, 0.9)], "A1"),
    ]
    first = fuse(scene, cameras, observations)
    second = fuse(scene, list(reversed(cameras)), list(reversed(observations)))
    assert first.to_dict()["fused_positions"] == second.to_dict()["fused_positions"]


@pytest.mark.parametrize("camera_count", [1, 2, 3, 4])
def test_arbitrary_camera_count(scene, camera_count):
    cameras = []
    observations = []
    for index in range(camera_count):
        camera_id = f"CAM_{index}"
        calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
        cameras.append(CameraConfig(camera_id, calibration))
        observations.append(create_observation(camera_id, [BoxObservation(2 + index * 2.5, 1, 3 + index * 2.5, 4, 0.9)]))
    result = fuse(scene, cameras, observations)
    assert result.person_count == camera_count


def test_outside_and_low_confidence_are_counted(scene):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    observation = create_observation("A", [BoxObservation(2, 1, 3, 4, 0.1), BoxObservation(20, 1, 21, 4, 0.9)])
    result = fuse(scene, [CameraConfig("A", calibration)], [observation], FusionOptions(min_confidence=0.2))
    assert result.person_count == 0
    assert result.metadata["excluded_low_confidence_count"] == 1
    assert result.metadata["dropped_outside_count"] == 1


def test_image_size_mismatch_skips_invalid_view(scene):
    good_calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    cameras = [CameraConfig("GOOD", good_calibration), CameraConfig("BAD", good_calibration)]
    observations = [
        create_observation("GOOD", [BoxObservation(2, 1, 3, 4, 0.9)]),
        create_observation("BAD", [BoxObservation(4, 1, 5, 4, 0.9)], width=90),
    ]
    result = fuse(scene, cameras, observations)
    assert result.person_count == 1
    assert "BAD" in result.metadata["invalid_camera_ids"]
    assert any("image size mismatch" in warning for warning in result.metadata["warnings"])


def test_missing_calibration_raises(scene):
    with pytest.raises(CalibrationError):
        fuse(scene, [CameraConfig("A", None)], [create_observation("A", [])])


def test_empty_observations_raise(scene):
    with pytest.raises(InvalidInputError):
        fuse(scene, [], [])


def test_result_is_json_serializable(scene):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    result = fuse(scene, [CameraConfig("A", calibration)], [create_observation("A", [])])
    json.dumps(result.to_dict())


def test_distortion_warning_is_recorded(scene):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0.1], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    result = fuse(scene, [CameraConfig("A", calibration)], [create_observation("A", [])])
    assert any("distortion" in warning for warning in result.metadata["warnings"])


def test_region_stats_overlap_independently(scene):
    scene.regions = [
        RegionConfig("R1", "one", [(1, 1), (5, 1), (5, 5), (1, 5)]),
        RegionConfig("R2", "two", [(3, 3), (7, 3), (7, 7), (3, 7)]),
    ]
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    result = fuse(scene, [CameraConfig("A", calibration)], [create_observation("A", [BoxObservation(3, 1, 4, 4, 0.9), BoxObservation(4, 1, 5, 4, 0.8)])])
    assert [stat.person_count for stat in result.region_stats] == [2, 2]
    assert result.region_stats[0].area_m2 == pytest.approx(16.0)


def test_zero_area_region_is_zero_density(scene):
    scene.regions = [RegionConfig("ZERO", polygon_m=[(1, 1), (2, 2), (3, 3)])]
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    result = fuse(scene, [CameraConfig("A", calibration)], [create_observation("A", [])])
    assert result.region_stats[0].area_m2 == 0
    assert result.region_stats[0].mean_density_person_per_m2 == 0
