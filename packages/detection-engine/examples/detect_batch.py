"""多张图片流式批量检测 Demo。"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from pathlib import Path

from crowdlens_detection import (
    DetectionContext,
    DetectionEngine,
    InferenceConfig,
)
from crowdlens_detection.image_input import ImageInput

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
WILDTRACK_CAMERA_IDS = {
    "C2": "CAM_002",
    "C5": "CAM_005",
    "C6": "CAM_006",
}


# 逐张产出图片路径与上下文，避免一次装入全部图像
def create_detection_items(
    image_paths: list[Path],
) -> Iterator[tuple[ImageInput, DetectionContext | None]]:
    for image_path in image_paths:
        camera_id = WILDTRACK_CAMERA_IDS.get(
            image_path.parent.name, image_path.parent.name
        )
        yield image_path, DetectionContext(camera_id=camera_id)


# 解析命令行参数并执行流式批量检测
def main() -> None:
    parser = argparse.ArgumentParser(description="多张图片流式批量检测 Demo。")
    parser.add_argument("image_dir", type=Path, help="图片目录")
    parser.add_argument("--model", type=Path, default=None, help="YOLO 权重路径")
    parser.add_argument("--confidence", type=float, default=0.40)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--max-det", type=int, default=300)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--limit", type=int, default=None)
    arguments = parser.parse_args()

    if not arguments.image_dir.is_dir():
        raise SystemExit(f"图片目录不存在: {arguments.image_dir}")
    image_paths = sorted(
        path
        for path in arguments.image_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )
    if arguments.limit is not None:
        image_paths = image_paths[: arguments.limit]
    if not image_paths:
        raise SystemExit(f"目录中没有支持的图片: {arguments.image_dir}")

    config = InferenceConfig(
        confidence=arguments.confidence,
        iou=arguments.iou,
        imgsz=arguments.imgsz,
        max_det=arguments.max_det,
        device=arguments.device,
    )
    engine = DetectionEngine(model_path=arguments.model, config=config)

    # 使用生成器逐张处理，只保留轻量统计值
    processed_count = 0
    total_person_count = 0
    total_inference_ms = 0.0
    for image_path, context in create_detection_items(image_paths):
        result = engine.detect(image_path, context)
        processed_count += 1
        total_person_count += result.person_count
        total_inference_ms += result.inference_ms
        camera_id = context.camera_id if context is not None else ""
        print(
            f"{image_path.name} camera={camera_id} count={result.person_count} "
            f"inference_ms={result.inference_ms:.1f}"
        )

    print(
        f"汇总: 图片数={processed_count} 总人数={total_person_count} "
        f"平均人数={total_person_count / processed_count:.2f} "
        f"平均推理={total_inference_ms / processed_count:.1f}ms"
    )


if __name__ == "__main__":
    main()
