from __future__ import annotations

import numpy as np
import pytest

from crowdlens_fusion.models import CalibrationModel, CameraConfig, SceneConfig


@pytest.fixture
def scene() -> SceneConfig:
    return SceneConfig(
        scene_id="SCENE",
        origin_x_m=0.0,
        origin_y_m=0.0,
        width_m=10.0,
        height_m=10.0,
        grid_resolution_m=1.0,
    )


def make_calibration(
    homography: list[list[float]] | None = None,
    width: int = 100,
    height: int = 100,
    calibration_id: str | None = None,
) -> CalibrationModel:
    return CalibrationModel(
        image_width=width,
        image_height=height,
        intrinsic_matrix=np.eye(3).tolist(),
        distortion_coeffs=[0.0, 0.0, 0.0, 0.0, 0.0],
        rotation_matrix=np.eye(3).tolist(),
        translation_vector=[0.0, 0.0, 1.0],
        homography_matrix=homography,
        calibration_id=calibration_id,
    )


def make_camera(camera_id: str, homography: list[list[float]] | None = None) -> CameraConfig:
    return CameraConfig(camera_id=camera_id, calibration=make_calibration(homography, calibration_id=f"CAL_{camera_id}"))
