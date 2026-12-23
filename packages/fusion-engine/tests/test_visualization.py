from __future__ import annotations

from crowdlens_fusion import fuse
from crowdlens_fusion.models import BoxObservation, CalibrationModel, CameraConfig, CameraObservation
from crowdlens_fusion.visualization.heatmap import render_heatmap_png


def test_heatmap_png_is_written(scene, tmp_path):
    calibration = CalibrationModel(100, 100, [[1,0,0],[0,1,0],[0,0,1]], [0], [[1,0,0],[0,1,0],[0,0,1]], [0,0,1])
    observation = CameraObservation("A", "CAP", None, 100, 100, [BoxObservation(2, 1, 3, 4, 0.9)])
    result = fuse(scene, [CameraConfig("A", calibration)], [observation])
    output_path = tmp_path / "heatmap.png"
    returned_path = render_heatmap_png(result, output_path)
    assert returned_path == output_path
    assert output_path.is_file()
    assert output_path.stat().st_size > 0
