"""提取阶段一使用的 WILDTRACK 三个摄像头视角。"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

DATASET_URL = "https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/Wildtrack/Wildtrack_dataset_full.zip"
CAMERA_PATHS = ("Image_subsets/C2/", "Image_subsets/C5/", "Image_subsets/C6/")


def parse_arguments() -> argparse.Namespace:
    """解析数据集压缩包与输出目录参数。"""
    parser = argparse.ArgumentParser(description="Extract WILDTRACK c2, c5 and c6 images for CrowdLens Phase 1.")
    parser.add_argument("--archive", type=Path, default=Path("datasets/Wildtrack_dataset_full.zip"))
    parser.add_argument("--output", type=Path, default=Path("datasets/wildtrack"))
    return parser.parse_args()


def extract_camera_images(archive_path: Path, output_path: Path) -> int:
    """从官方压缩包提取 c2、c5、c6 的 PNG 源帧。"""
    if not archive_path.is_file():
        raise FileNotFoundError(f"Dataset archive not found: {archive_path}\nDownload: {DATASET_URL}")

    extracted = 0
    matched_frames: set[str] = set()
    with zipfile.ZipFile(archive_path) as archive:
        # 只选择契约指定的三个视角，避免解压数据集中无关文件。
        image_entries = [info for info in archive.infolist() if info.filename.endswith(".png") and any(f"/{camera_path}" in f"/{info.filename}" for camera_path in CAMERA_PATHS)]
        if not image_entries:
            raise ValueError("The official archive does not contain Image_subsets/C2, C5 and C6 paths")

        # 保留压缩包内的视角目录与原始帧文件名。
        for info in image_entries:
            normalized_path = Path(info.filename)
            camera_folder = next(camera for camera in CAMERA_PATHS if f"/{camera}" in f"/{info.filename}")
            frame_id = normalized_path.stem
            target_path = output_path / camera_folder / normalized_path.name
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target_path.open("wb") as target:
                target.write(source.read())
            matched_frames.add(frame_id)
            extracted += 1

    print(f"Extracted {extracted} PNG images from c2/c5/c6 to {output_path}")
    print(f"Source frames: {len(matched_frames)} unique frame ids; exact three-view matches are assembled by Simulator")
    return extracted


if __name__ == "__main__":
    arguments = parse_arguments()
    extract_camera_images(arguments.archive, arguments.output)
