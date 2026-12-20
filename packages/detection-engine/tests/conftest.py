"""Detection Engine 测试夹具。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = PACKAGE_ROOT.parents[1]
SRC_ROOT = PACKAGE_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

WEIGHTS_PATH = PACKAGE_ROOT / "weights" / "yolov8n.pt"
SAMPLE_IMAGES_ROOT = (
    REPOSITORY_ROOT
    / "datasets"
    / "wildtrack"
    / "Wildtrack_dataset"
    / "Image_subsets"
)
SAMPLE_FRAME_INDEX = 325
SAMPLE_IMAGES = {
    "C2": ("CAM_002", SAMPLE_IMAGES_ROOT / "C2" / f"{SAMPLE_FRAME_INDEX:08d}.png"),
    "C5": ("CAM_005", SAMPLE_IMAGES_ROOT / "C5" / f"{SAMPLE_FRAME_INDEX:08d}.png"),
    "C6": ("CAM_006", SAMPLE_IMAGES_ROOT / "C6" / f"{SAMPLE_FRAME_INDEX:08d}.png"),
}


@pytest.fixture(scope="session")
def weights_path() -> Path:
    if not WEIGHTS_PATH.is_file():
        pytest.skip(
            "缺少 YOLOv8n 权重文件，请按 packages/detection-engine/README.md 下载 "
            "yolov8n.pt 到 packages/detection-engine/weights/"
        )
    return WEIGHTS_PATH


@pytest.fixture(scope="session")
def wildtrack_samples() -> dict[str, tuple[str, Path]]:
    missing = [str(path) for _, path in SAMPLE_IMAGES.values() if not path.is_file()]
    if missing:
        pytest.skip("缺少 WILDTRACK 实验图片，请先运行实验样本提取脚本: " + ", ".join(missing))
    return SAMPLE_IMAGES


@pytest.fixture(scope="session")
def detection_engine(weights_path: Path):
    from crowdlens_detection import DetectionEngine

    return DetectionEngine(model_path=weights_path)
