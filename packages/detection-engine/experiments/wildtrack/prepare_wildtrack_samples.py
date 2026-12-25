"""从官方 WILDTRACK 归档提取检测实验所需的 C2/C5/C6 帧与标注。"""

from __future__ import annotations

import argparse
import json
import struct
import zipfile
import zlib
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_ARCHIVE_PATH = REPOSITORY_ROOT / "datasets" / "Wildtrack_dataset_full.zip"
DEFAULT_OUTPUT_ROOT = REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset"
DEFAULT_FRAME_INDICES = (
    150,
    170,
    325,
    350,
    785,
    895,
    910,
    935,
    1560,
    1820,
)
WILDTRACK_VIEW_DIRECTORIES = ("C2", "C5", "C6")


# 读取归档条目；官方归档缺少 Zip64 记录，需要尝试修正 4GB 偏移
def read_archive_entry(archive: zipfile.ZipFile, archive_path: Path, name: str) -> bytes:
    info = archive.getinfo(name)
    archive_size = archive_path.stat().st_size
    with archive_path.open("rb") as source:
        for offset_delta in (0, -2**32, 2**32):
            offset = info.header_offset + offset_delta
            if offset < 0 or offset > archive_size - 30:
                continue
            source.seek(offset)
            header = source.read(30)
            if header[:4] != b"PK\x03\x04":
                continue
            (
                sign,
                version,
                flags,
                method,
                modify_time,
                modify_date,
                crc,
                compressed_size,
                uncompressed_size,
                name_length,
                extra_length,
            ) = struct.unpack("<IHHHHHIIIHH", header)
            entry_name = source.read(name_length).decode("utf-8", "replace")
            source.read(extra_length)
            if entry_name != name:
                continue
            compressed_data = source.read(info.compress_size)
            if method == 0:
                return compressed_data
            return zlib.decompress(compressed_data, -15)
    raise RuntimeError(f"无法在归档中定位条目: {name}")


# 扫描归档中 C2/C5/C6 三个视角共有的源帧编号
def list_archive_view_frames(archive_path: Path) -> tuple[int, ...]:
    view_frames: dict[str, set[int]] = {directory: set() for directory in WILDTRACK_VIEW_DIRECTORIES}
    with zipfile.ZipFile(archive_path) as archive:
        for name in archive.namelist():
            parts = name.split("/")
            if (
                len(parts) == 4
                and parts[0] == "Wildtrack_dataset"
                and parts[1] == "Image_subsets"
                and parts[2] in view_frames
                and parts[3].lower().endswith(".png")
            ):
                stem = Path(parts[3]).stem
                if stem.isdigit():
                    view_frames[parts[2]].add(int(stem))
    common_frames = set.intersection(*view_frames.values())
    return tuple(sorted(common_frames))


# 提取全部标注与所选帧的 C2/C5/C6 原图
def extract_samples(
    archive_path: Path,
    output_root: Path,
    frame_indices: tuple[int, ...],
) -> dict[str, int]:
    if not archive_path.is_file():
        raise FileNotFoundError(f"找不到 WILDTRACK 官方归档: {archive_path}")

    archive = zipfile.ZipFile(archive_path)
    entries = sorted(
        name
        for name in archive.namelist()
        if name.startswith("Wildtrack_dataset/annotations_positions/")
        and name.endswith(".json")
    )
    annotation_dir = output_root / "annotations_positions"
    annotation_dir.mkdir(parents=True, exist_ok=True)
    for name in entries:
        data = read_archive_entry(archive, archive_path, name)
        (annotation_dir / Path(name).name).write_bytes(data)

    extracted_images = 0
    for frame_index in frame_indices:
        for view_directory in WILDTRACK_VIEW_DIRECTORIES:
            name = (
                f"Wildtrack_dataset/Image_subsets/{view_directory}/"
                f"{frame_index:08d}.png"
            )
            data = read_archive_entry(archive, archive_path, name)
            target_path = (
                output_root / "Image_subsets" / view_directory / f"{frame_index:08d}.png"
            )
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(data)
            extracted_images += 1

    return {"annotations": len(entries), "images": extracted_images}


# 解析命令行参数并执行样本提取
def main() -> None:
    parser = argparse.ArgumentParser(description="提取 WILDTRACK 检测实验样本。")
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--frames", type=int, nargs="+", default=list(DEFAULT_FRAME_INDICES))
    parser.add_argument(
        "--all-frames",
        action="store_true",
        help="提取 C2/C5/C6 归档内全部共有帧（Simulator 导入超过 10 张时需要）",
    )
    arguments = parser.parse_args()

    # 指定全部帧时扫描归档内三视角共有的帧编号，否则使用默认或命令行指定的帧
    if arguments.all_frames:
        frame_indices = list_archive_view_frames(arguments.archive)
    else:
        frame_indices = tuple(arguments.frames)
    summary = extract_samples(
        arguments.archive,
        arguments.output_root,
        frame_indices,
    )
    print(
        f"提取完成: annotations={summary['annotations']} "
        f"images={summary['images']} output={arguments.output_root}"
    )


if __name__ == "__main__":
    main()
