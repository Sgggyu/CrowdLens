from __future__ import annotations

import numpy as np
import pytest

from crowdlens_fusion.calibration.homography import (
    build_ground_homography,
    image_pixel_to_ground,
    project_pixels_to_ground,
    solve_homography_from_points,
)
from crowdlens_fusion.errors import CalibrationError
from crowdlens_fusion.models import CalibrationModel


def create_extrinsic_calibration(unit: str, translation: list[float]) -> CalibrationModel:
    return CalibrationModel(
        image_width=100,
        image_height=100,
        intrinsic_matrix=np.eye(3).tolist(),
        distortion_coeffs=[0.0],
        rotation_matrix=np.eye(3).tolist(),
        translation_vector=translation,
        coordinate_unit=unit,
    )


def test_m_and_cm_translation_are_equivalent():
    meter_homography = build_ground_homography(create_extrinsic_calibration("m", [0.0, 0.0, 1.0]))
    centimeter_homography = build_ground_homography(create_extrinsic_calibration("cm", [0.0, 0.0, 100.0]))
    assert np.allclose(meter_homography, centimeter_homography)


def test_direct_homography_is_used():
    expected = np.array([[2.0, 0.0, 1.0], [0.0, 3.0, 2.0], [0.0, 0.0, 1.0]])
    calibration = create_extrinsic_calibration("m", [0.0, 0.0, 1.0])
    calibration.homography_matrix = expected.tolist()
    assert np.allclose(build_ground_homography(calibration), expected)


def test_pixel_projection_and_invalid_w():
    homography = [[2.0, 0.0, 0.0], [0.0, 3.0, 0.0], [0.0, 0.0, 1.0]]
    assert image_pixel_to_ground(homography, (4.0, 9.0)) == pytest.approx((2.0, 3.0))
    assert project_pixels_to_ground(homography, [(4.0, 9.0), (float("nan"), 1.0)])[1] is None


def test_solve_homography_from_four_points():
    world = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]
    expected = np.array([[2.0, 0.0, 10.0], [0.0, 2.0, 20.0], [0.0, 0.0, 1.0]])
    image = []
    for x, y in world:
        projected = expected @ np.array([x, y, 1.0])
        image.append((projected[0] / projected[2], projected[1] / projected[2]))
    solved = np.asarray(solve_homography_from_points(image, world))
    solved /= solved[2, 2]
    assert np.allclose(solved, expected, atol=1e-6)


def test_bad_calibration_raises():
    calibration = create_extrinsic_calibration("inch", [0.0, 0.0, 1.0])
    with pytest.raises(CalibrationError):
        build_ground_homography(calibration)


def test_bad_rotation_raises():
    calibration = create_extrinsic_calibration("m", [0.0, 0.0, 1.0])
    calibration.rotation_matrix = [[1.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 1.0]]
    with pytest.raises(CalibrationError):
        build_ground_homography(calibration)
