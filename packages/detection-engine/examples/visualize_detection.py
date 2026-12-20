"""检测框可视化 Demo。"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from crowdlens_detection import DetectionContext, DetectionEngine, InferenceConfig
from crowdlens_detection.image_input import load_image_array
from crowdlens_detection.visualization import draw_detection_boxes


# 解析命令行参数并生成检测框可视化图像
def main() -> None:
    parser = argparse.ArgumentParser(description="检测框可视化 Demo。")
    parser.add_argument("image", type=Path, help="输入图片路径")
    parser.add_argument("--output", type=Path, required=True, help="输出图片路径")
    parser.add_argument("--model", type=Path, default=None, help="YOLO 权重路径")
    parser.add_argument("--confidence", type=float, default=0.40)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--max-det", type=int, default=300)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--camera-id", default=None)
    arguments = parser.parse_args()

    image_array = load_image_array(arguments.image)
    engine = DetectionEngine(
        model_path=arguments.model,
        config=InferenceConfig(
            confidence=arguments.confidence,
            iou=arguments.iou,
            imgsz=arguments.imgsz,
            max_det=arguments.max_det,
            device=arguments.device,
        ),
    )
    result = engine.detect(image_array, DetectionContext(camera_id=arguments.camera_id))
    visualized_image = draw_detection_boxes(image_array, result)

    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(arguments.output), visualized_image):
        raise SystemExit(f"可视化图片写入失败: {arguments.output}")
    print(
        f"人数={result.person_count} 推理耗时={result.inference_ms:.1f}ms "
        f"输出={arguments.output}"
    )


if __name__ == "__main__":
    main()
