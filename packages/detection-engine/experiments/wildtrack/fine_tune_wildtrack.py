"""使用 WILDTRACK 标注框微调 YOLOv8n 并对比微调前后指标（可选实验）。"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from crowdlens_detection.engine import configure_ultralytics_environment, load_yolo_model
from crowdlens_detection.image_input import load_image_array
from sweep_params import (
    DEFAULT_DATA_ROOT,
    CONFIDENCE_THRESHOLDS,
    VIEW_SPECS,
    evaluate_predictions,
    load_visible_ground_truth_boxes,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_FINETUNE_ROOT = REPOSITORY_ROOT / "datasets" / "wildtrack_finetune"
DEFAULT_WEIGHTS = REPOSITORY_ROOT / "packages" / "detection-engine" / "weights" / "yolov8n.pt"
DEFAULT_TRAIN_FRAMES = (150, 170, 325, 350, 785, 895, 910)
DEFAULT_VAL_FRAMES = (935, 1560, 1820)
IMAGE_WIDTH = 1920
IMAGE_HEIGHT = 1080


# 将标注框转换为 YOLO 归一化 label 文本
def convert_boxes_to_yolo_lines(boxes) -> str:
    lines = []
    for xmin, ymin, xmax, ymax in boxes:
        center_x = ((xmin + xmax) / 2.0) / IMAGE_WIDTH
        center_y = ((ymin + ymax) / 2.0) / IMAGE_HEIGHT
        width = (xmax - xmin) / IMAGE_WIDTH
        height = (ymax - ymin) / IMAGE_HEIGHT
        lines.append(
            f"0 {center_x:.6f} {center_y:.6f} {width:.6f} {height:.6f}"
        )
    return "\n".join(lines)


# 构建 YOLO 训练/验证目录与数据集 YAML
def prepare_dataset(data_root: Path, output_root: Path, train_frames, val_frames) -> Path:
    for split_name, frames in (("train", train_frames), ("val", val_frames)):
        image_dir = output_root / "images" / split_name
        label_dir = output_root / "labels" / split_name
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        for frame_index in frames:
            annotation_path = data_root / "annotations_positions" / f"{frame_index:08d}.json"
            for view_spec in VIEW_SPECS:
                image_path = (
                    data_root
                    / "Image_subsets"
                    / str(view_spec["directory"])
                    / f"{frame_index:08d}.png"
                )
                target_image = image_dir / f"{view_spec['view_key']}_{frame_index:08d}.png"
                target_label = label_dir / f"{view_spec['view_key']}_{frame_index:08d}.txt"
                if not image_path.is_file() or not annotation_path.is_file():
                    raise FileNotFoundError(f"缺少训练数据: {image_path} / {annotation_path}")
                if not target_image.exists():
                    shutil.copyfile(image_path, target_image)
                boxes = load_visible_ground_truth_boxes(
                    annotation_path, view_spec["view_num"]
                )
                target_label.write_text(convert_boxes_to_yolo_lines(boxes), encoding="utf-8")
    dataset_yaml = output_root / "wildtrack_person.yaml"
    dataset_yaml.write_text(
        "path: "
        + str(output_root)
        + "\ntrain: images/train\nval: images/val\nnames:\n  0: person\n",
        encoding="utf-8",
    )
    return dataset_yaml


# 用指定权重评估验证帧上的置信度阈值指标
def evaluate_weights(weights_path: Path, data_root: Path, frames) -> dict:
    configure_ultralytics_environment()
    model = load_yolo_model(weights_path)
    records = []
    images = []
    for frame_index in frames:
        annotation_path = data_root / "annotations_positions" / f"{frame_index:08d}.json"
        for view_spec in VIEW_SPECS:
            image_path = (
                data_root
                / "Image_subsets"
                / str(view_spec["directory"])
                / f"{frame_index:08d}.png"
            )
            records.append(
                {
                    "frame_index": frame_index,
                    "view_key": view_spec["view_key"],
                    "ground_truth": load_visible_ground_truth_boxes(
                        annotation_path, view_spec["view_num"]
                    ),
                }
            )
            images.append(load_image_array(image_path))
    predictions = []
    for image_array in images:
        raw = model.predict(
            source=image_array,
            conf=0.05,
            iou=0.45,
            imgsz=640,
            max_det=1000,
            classes=[0],
            agnostic_nms=False,
            device="cpu",
            verbose=False,
        )
        boxes = []
        prediction_boxes = raw[0].boxes
        if prediction_boxes is not None:
            xyxy = prediction_boxes.xyxy.cpu().numpy()
            conf = prediction_boxes.conf.cpu().numpy()
            for coordinates, confidence in zip(xyxy, conf):
                boxes.append(
                    {
                        "x1": float(coordinates[0]),
                        "y1": float(coordinates[1]),
                        "x2": float(coordinates[2]),
                        "y2": float(coordinates[3]),
                        "confidence": float(confidence),
                    }
                )
        predictions.append({"boxes": boxes})
        del raw
    per_threshold = []
    for threshold in CONFIDENCE_THRESHOLDS:
        metrics = evaluate_predictions(records, predictions, threshold)
        metrics.update({"imgsz": 640, "iou": 0.45, "weights": weights_path.name})
        per_threshold.append(metrics)
    return {"per_threshold": per_threshold}


# 主流程：准备数据、训练、评估微调前后指标
def run_fine_tune(arguments) -> dict:
    configure_ultralytics_environment()
    data_root = Path(arguments.data_root).expanduser().resolve()
    output_root = Path(arguments.output_dir).expanduser().resolve()
    weights_path = Path(arguments.weights).expanduser().resolve()
    dataset_yaml = prepare_dataset(
        data_root, output_root, tuple(arguments.train_frames), tuple(arguments.val_frames)
    )

    # 先用基线权重复制配置并训练微调模型
    from ultralytics import YOLO

    model = YOLO(str(weights_path))
    train_result = model.train(
        data=str(dataset_yaml),
        epochs=arguments.epochs,
        imgsz=arguments.imgsz,
        batch=arguments.batch,
        device="cpu",
        workers=0,
        project=str(output_root / "runs"),
        name=arguments.run_name,
        exist_ok=True,
        plots=False,
        verbose=False,
    )
    best_weights = Path(train_result.save_dir) / "weights" / "best.pt"
    if not best_weights.is_file():
        best_weights = Path(train_result.save_dir) / "weights" / "last.pt"
    fine_tuned_metrics = evaluate_weights(
        best_weights, data_root, tuple(arguments.val_frames)
    )
    baseline_metrics = evaluate_weights(
        weights_path, data_root, tuple(arguments.val_frames)
    )
    return {
        "weights": str(weights_path),
        "best_weights": str(best_weights),
        "train_frames": list(arguments.train_frames),
        "val_frames": list(arguments.val_frames),
        "epochs": arguments.epochs,
        "baseline": baseline_metrics,
        "fine_tuned": fine_tuned_metrics,
    }


# 解析命令行参数
def main() -> None:
    parser = argparse.ArgumentParser(description="WILDTRACK YOLOv8n 微调与对比实验。")
    parser.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT))
    parser.add_argument("--output-dir", default=str(DEFAULT_FINETUNE_ROOT))
    parser.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    parser.add_argument("--train-frames", type=int, nargs="+", default=list(DEFAULT_TRAIN_FRAMES))
    parser.add_argument("--val-frames", type=int, nargs="+", default=list(DEFAULT_VAL_FRAMES))
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--run-name", default="wildtrack_finetune")
    parser.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parent / "results" / "wildtrack_finetune_results.json"),
    )
    arguments = parser.parse_args()
    summary = run_fine_tune(arguments)
    output_path = Path(arguments.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
