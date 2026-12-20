"""单张图片人员检测 Demo。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from crowdlens_detection import DetectionContext, DetectionEngine, InferenceConfig


# 解析命令行参数并执行单张图片检测
def main() -> None:
    parser = argparse.ArgumentParser(description="单张图片人员检测 Demo。")
    parser.add_argument("image", type=Path, help="输入图片路径")
    parser.add_argument("--model", type=Path, default=None, help="YOLO 权重路径")
    parser.add_argument("--confidence", type=float, default=0.40)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--max-det", type=int, default=300)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--capture-id", default=None)
    parser.add_argument("--camera-id", default=None)
    parser.add_argument("--output-json", type=Path, default=None)
    arguments = parser.parse_args()

    config = InferenceConfig(
        confidence=arguments.confidence,
        iou=arguments.iou,
        imgsz=arguments.imgsz,
        max_det=arguments.max_det,
        device=arguments.device,
    )
    engine = DetectionEngine(model_path=arguments.model, config=config)
    result = engine.detect(
        arguments.image,
        DetectionContext(
            capture_id=arguments.capture_id,
            camera_id=arguments.camera_id,
        ),
    )
    payload = result.to_dict()
    print(json.dumps(payload, ensure_ascii=False, indent=2))

    if arguments.output_json is not None:
        arguments.output_json.parent.mkdir(parents=True, exist_ok=True)
        arguments.output_json.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已写入: {arguments.output_json}")


if __name__ == "__main__":
    main()
