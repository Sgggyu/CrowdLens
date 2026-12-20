"""检测输入图像读取与校验测试。"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from crowdlens_detection.errors import InvalidImageError
from crowdlens_detection.image_input import load_image_array


def create_valid_image_array() -> np.ndarray:
    return np.full((48, 64, 3), 127, dtype=np.uint8)


def test_loads_image_path_and_array():
    image_array = create_valid_image_array()
    assert load_image_array(image_array) is image_array

    encoded_ok, encoded = cv2.imencode(".png", image_array)
    assert encoded_ok
    image_path = Path("/tmp/crowdlens_test_input.png")
    image_path.write_bytes(encoded.tobytes())
    try:
        loaded = load_image_array(image_path)
        assert loaded.shape == (48, 64, 3)
        assert loaded.dtype == np.uint8
        assert load_image_array(str(image_path)).shape == (48, 64, 3)
    finally:
        image_path.unlink(missing_ok=True)


def test_missing_file_reports_clear_error(tmp_path: Path):
    with pytest.raises(InvalidImageError, match="图像文件不存在"):
        load_image_array(tmp_path / "missing.png")


def test_empty_and_corrupt_file_reports_clear_error(tmp_path: Path):
    empty_path = tmp_path / "empty.png"
    empty_path.write_bytes(b"")
    with pytest.raises(InvalidImageError, match="图像文件为空"):
        load_image_array(empty_path)

    corrupt_path = tmp_path / "corrupt.jpg"
    corrupt_path.write_bytes(b"not-a-real-image")
    with pytest.raises(InvalidImageError, match="无法解码图像文件"):
        load_image_array(corrupt_path)


def test_invalid_array_inputs_report_clear_error():
    with pytest.raises(InvalidImageError, match="H×W×3"):
        load_image_array(np.zeros((10, 10), dtype=np.uint8))
    with pytest.raises(InvalidImageError, match="H×W×3"):
        load_image_array(np.zeros((10, 10, 4), dtype=np.uint8))
    with pytest.raises(InvalidImageError, match="uint8"):
        load_image_array(np.zeros((10, 10, 3), dtype=np.float32))
    with pytest.raises(InvalidImageError, match="宽高不能为空"):
        load_image_array(np.zeros((0, 10, 3), dtype=np.uint8))
    with pytest.raises(InvalidImageError, match="不支持的图像输入类型"):
        load_image_array(["not-image"])
