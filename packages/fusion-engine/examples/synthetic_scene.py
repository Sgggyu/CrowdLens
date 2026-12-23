"""运行一个不依赖外部数据的合成融合示例。"""

from __future__ import annotations

import argparse

from crowdlens_fusion import fuse
from crowdlens_fusion.models import (
    BoxObservation,
    CalibrationModel,
    CameraConfig,
    CameraObservation,
    FusionOptions,
    RegionConfig,
    SceneConfig,
)
from crowdlens_fusion.visualization.heatmap import render_heatmap_png


def create_calibration(offset_x: float) -> CalibrationModel:
    return CalibrationModel(
        image_width=1000,
        image_height=1000,
        intrinsic_matrix=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        distortion_coeffs=[0.0, 0.0, 0.0, 0.0, 0.0],
        rotation_matrix=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        translation_vector=[offset_x, 0.0, 1.0],
        calibration_id=f"CAL_{offset_x}",
    )


def create_example_inputs() -> tuple[SceneConfig, list[CameraConfig], list[CameraObservation]]:
    scene = SceneConfig(
        scene_id="SYNTHETIC_SCENE",
        origin_x_m=0.0,
        origin_y_m=0.0,
        width_m=10.0,
        height_m=10.0,
        grid_resolution_m=0.5,
        regions=[
            RegionConfig(
                region_id="CENTER",
                name="Center",
                polygon_m=[(3.0, 3.0), (7.0, 3.0), (7.0, 7.0), (3.0, 7.0)],
            )
        ],
    )
    cameras = [
        CameraConfig(camera_id="CAM_A", calibration=create_calibration(0.0)),
        CameraConfig(camera_id="CAM_B", calibration=create_calibration(0.0)),
    ]
    observations = [
        CameraObservation(
            camera_id="CAM_A",
            capture_id="CAP_A",
            image_width=1000,
            image_height=1000,
            boxes=[
                BoxObservation(3.6, 3.0, 4.4, 4.0, 0.92),
                BoxObservation(6.0, 6.0, 6.8, 7.0, 0.80),
            ],
        ),
        CameraObservation(
            camera_id="CAM_B",
            capture_id="CAP_B",
            image_width=1000,
            image_height=1000,
            boxes=[
                BoxObservation(3.7, 3.0, 4.3, 4.0, 0.88),
                BoxObservation(8.0, 8.0, 8.8, 9.0, 0.75),
            ],
        ),
    ]
    return scene, cameras, observations


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a synthetic CrowdLens fusion example")
    parser.add_argument("--output", type=str, default="", help="optional heatmap PNG path")
    arguments = parser.parse_args()

    scene, cameras, observations = create_example_inputs()
    result = fuse(scene, cameras, observations, FusionOptions(match_distance_m=0.5))
    grid_integral = sum(sum(row) for row in result.density_grid.values) * result.density_grid.cell_size_m**2
    print(f"person_count={result.person_count}")
    print(f"grid_integral={grid_integral:.6f}")
    for stat in result.region_stats:
        print(f"region={stat.region_id} count={stat.person_count} density={stat.mean_density_person_per_m2:.6f}")
    if arguments.output:
        print(f"heatmap={render_heatmap_png(result, arguments.output)}")


if __name__ == "__main__":
    main()
