"""使用 WILDTRACK 标注框微调 YOLOv8n 并对比微调前后指标（含归档抽帧与标签裁剪）。"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import numpy as np

from crowdlens_detection.engine import configure_ultralytics_environment, load_yolo_model
from crowdlens_detection.image_input import load_image_array
from prepare_wildtrack_samples import read_archive_entry
from sweep_params import VIEW_SPECS, evaluate_predictions

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_ARCHIVE_PATH = REPOSITORY_ROOT / "datasets" / "Wildtrack_dataset_full.zip"
DEFAULT_ANNOTATION_ROOT = (
    REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "annotations_positions"
)
DEFAULT_OUTPUT_ROOT = REPOSITORY_ROOT / "datasets" / "wildtrack_finetune_v2"
DEFAULT_WEIGHTS = REPOSITORY_ROOT / "packages" / "detection-engine" / "weights" / "yolov8n.pt"
DEFAULT_IMAGE_ROOT = (
    REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "Image_subsets"
)
DEFAULT_VAL_FRAMES = (150, 170, 325, 350, 785, 895, 910, 935, 1560, 1820)
DEFAULT_CONFIDENCES = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50)
IMAGE_WIDTH = 1920
IMAGE_HEIGHT = 1080


# 读取指定视角的可见标注框并裁剪到图像范围
def load_visible_clipped_boxes(annotation_path: Path, view_num: int):
    records = json.loads(annotation_path.read_text(encoding="utf-8"))
    boxes = []
    for record in records:
        view = next((item for item in record["views"] if item["viewNum"] == view_num), None)
        if view is None:
            continue
        original_xmin = float(view["xmin"])
        original_ymin = float(view["ymin"])
        original_xmax = float(view["xmax"])
        original_ymax = float(view["ymax"])
        if (
            original_xmin < 0
            or original_ymin < 0
            or original_xmax <= original_xmin
            or original_ymax <= original_ymin
        ):
            continue
        xmin = max(0.0, min(float(IMAGE_WIDTH), original_xmin))
        ymin = max(0.0, min(float(IMAGE_HEIGHT), original_ymin))
        xmax = max(0.0, min(float(IMAGE_WIDTH), original_xmax))
        ymax = max(0.0, min(float(IMAGE_HEIGHT), original_ymax))
        if xmax - xmin < 2 or ymax - ymin < 2:
            continue
        boxes.append((xmin, ymin, xmax, ymax))
    return boxes


# 将标注框转换为 YOLO 归一化 label 文本
def convert_boxes_to_yolo_lines(boxes) -> str:
    lines = []
    for xmin, ymin, xmax, ymax in boxes:
        center_x = ((xmin + xmax) / 2.0) / IMAGE_WIDTH
        center_y = ((ymin + ymax) / 2.0) / IMAGE_HEIGHT
        width = (xmax - xmin) / IMAGE_WIDTH
        height = (ymax - ymin) / IMAGE_HEIGHT
        lines.append(f"0 {center_x:.6f} {center_y:.6f} {width:.6f} {height:.6f}")
    return "\n".join(lines)


# 选择训练帧：一半取场景人数最多的密集帧，一半在剩余帧中均匀抽样
def select_train_frames(
    annotation_root: Path, val_frames: tuple[int, ...], frame_count: int
) -> list[int]:
    annotation_files = sorted(annotation_root.glob("*.json"))
    all_frames = [int(path.stem) for path in annotation_files if path.stem.isdigit()]
    candidates = [frame for frame in all_frames if frame not in set(val_frames)]
    person_counts = {
        frame: len(json.loads((annotation_root / f"{frame:08d}.json").read_text(encoding="utf-8")))
        for frame in candidates
    }
    dense_count = frame_count // 2
    dense_frames = sorted(candidates, key=lambda frame: (-person_counts[frame], frame))[:dense_count]
    dense_set = set(dense_frames)
    remaining = [frame for frame in candidates if frame not in dense_set]
    uniform_count = frame_count - len(dense_frames)
    if uniform_count > 0 and remaining:
        indexes = np.linspace(0, len(remaining) - 1, uniform_count).round().astype(int)
        uniform_frames = []
        for index in indexes:
            frame = remaining[int(index)]
            if frame not in uniform_frames:
                uniform_frames.append(frame)
        # 均匀抽样去重后不足时按顺序补齐
        for frame in remaining:
            if len(uniform_frames) >= uniform_count:
                break
            if frame not in uniform_frames:
                uniform_frames.append(frame)
    else:
        uniform_frames = []
    return sorted(set(dense_frames + uniform_frames))


# 构建 YOLO 训练/验证目录、裁剪标签与数据集 YAML，图像可从归档按需抽取
def prepare_dataset(
    archive_path: Path,
    annotation_root: Path,
    output_root: Path,
    train_frames: list[int],
    val_frames: tuple[int, ...],
) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    archive = zipfile.ZipFile(archive_path)
    for split_name, frames in (("train", train_frames), ("val", list(val_frames))):
        image_dir = output_root / "images" / split_name
        label_dir = output_root / "labels" / split_name
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        for frame_index in frames:
            annotation_path = annotation_root / f"{frame_index:08d}.json"
            for view_spec in VIEW_SPECS:
                target_image = image_dir / f"{view_spec['view_key']}_{frame_index:08d}.png"
                target_label = label_dir / f"{view_spec['view_key']}_{frame_index:08d}.txt"
                if not target_image.exists():
                    archive_name = (
                        f"Wildtrack_dataset/Image_subsets/{view_spec['directory']}/"
                        f"{frame_index:08d}.png"
                    )
                    target_image.write_bytes(read_archive_entry(archive, archive_path, archive_name))
                boxes = load_visible_clipped_boxes(annotation_path, view_spec["view_num"])
                target_label.write_text(convert_boxes_to_yolo_lines(boxes), encoding="utf-8")
    archive.close()
    dataset_yaml = output_root / "wildtrack_person.yaml"
    dataset_yaml.write_text(
        "path: "
        + str(output_root)
        + "\ntrain: images/train\nval: images/val\nnames:\n  0: person\n",
        encoding="utf-8",
    )
    return dataset_yaml


# 用指定权重评估验证帧上的置信度阈值指标
def evaluate_weights(
    weights_path: Path,
    annotation_root: Path,
    frames: tuple[int, ...],
    image_root: Path,
    view_specs=VIEW_SPECS,
    flat_layout: bool = False,
) -> dict:
    configure_ultralytics_environment()
    model = load_yolo_model(weights_path)
    records = []
    images = []
    for frame_index in frames:
        annotation_path = annotation_root / f"{frame_index:08d}.json"
        for view_spec in view_specs:
            if flat_layout:
                image_path = image_root / f"{view_spec['view_key']}_{frame_index:08d}.png"
            else:
                image_path = image_root / view_spec["directory"] / f"{frame_index:08d}.png"
            records.append(
                {
                    "frame_index": frame_index,
                    "view_key": view_spec["view_key"],
                    "ground_truth": load_visible_clipped_boxes(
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
    for threshold in DEFAULT_CONFIDENCES:
        metrics = evaluate_predictions(records, predictions, threshold)
        metrics.update({"imgsz": 640, "iou": 0.45, "weights": weights_path.name})
        per_threshold.append(metrics)
    return {"per_threshold": per_threshold}


# 主流程：准备数据、训练、评估微调前后指标
def run_fine_tune(arguments) -> dict:
    configure_ultralytics_environment()
    archive_path = Path(arguments.archive).expanduser().resolve()
    annotation_root = Path(arguments.annotation_root).expanduser().resolve()
    output_root = Path(arguments.output_dir).expanduser().resolve()
    weights_path = Path(arguments.weights).expanduser().resolve()
    val_frames = tuple(arguments.val_frames)

    if arguments.train_frames:
        train_frames = sorted(set(arguments.train_frames))
    else:
        train_frames = select_train_frames(
            annotation_root, val_frames, arguments.train_frame_count
        )
    dataset_yaml = prepare_dataset(
        archive_path, annotation_root, output_root, train_frames, val_frames
    )
    print(
        f"dataset ready: train_frames={len(train_frames)} "
        f"train_images={len(train_frames) * len(VIEW_SPECS)} val_images={len(val_frames) * len(VIEW_SPECS)}",
        flush=True,
    )

    # 以预训练权重为起点，冻结 backbone 并用较低学习率微调，避免小数据训练破坏置信度校准
    from ultralytics import YOLO

    model = YOLO(str(weights_path))
    train_result = model.train(
        data=str(dataset_yaml),
        epochs=arguments.epochs,
        imgsz=arguments.imgsz,
        batch=arguments.batch,
        device="cpu",
        workers=0,
        optimizer="AdamW",
        lr0=arguments.lr0,
        cos_lr=True,
        freeze=arguments.freeze,
        mosaic=arguments.mosaic,
        scale=arguments.scale,
        project=str(output_root / "runs"),
        name=arguments.run_name,
        exist_ok=True,
        plots=False,
        verbose=False,
    )
    best_weights = Path(train_result.save_dir) / "weights" / "best.pt"
    if not best_weights.is_file():
        best_weights = Path(train_result.save_dir) / "weights" / "last.pt"
    baseline = evaluate_weights(
        weights_path,
        annotation_root,
        val_frames,
        DEFAULT_IMAGE_ROOT,
    )
    fine_tuned = evaluate_weights(
        best_weights,
        annotation_root,
        val_frames,
        output_root / "images" / "val",
        flat_layout=True,
    )
    return {
        "weights": str(weights_path),
        "best_weights": str(best_weights),
        "train_frames": train_frames,
        "val_frames": list(val_frames),
        "epochs": arguments.epochs,
        "imgsz": arguments.imgsz,
        "batch": arguments.batch,
        "freeze": arguments.freeze,
        "lr0": arguments.lr0,
        "mosaic": arguments.mosaic,
        "baseline": baseline,
        "fine_tuned": fine_tuned,
    }


# 解析命令行参数
def main() -> None:
    parser = argparse.ArgumentParser(description="WILDTRACK YOLOv8n 微调与对比实验。")
    parser.add_argument("--archive", default=str(DEFAULT_ARCHIVE_PATH))
    parser.add_argument("--annotation-root", default=str(DEFAULT_ANNOTATION_ROOT))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    parser.add_argument("--train-frames", type=int, nargs="*", default=None)
    parser.add_argument("--train-frame-count", type=int, default=48)
    parser.add_argument("--val-frames", type=int, nargs="+", default=list(DEFAULT_VAL_FRAMES))
    parser.add_argument("--epochs", type=int, default=18)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--freeze", type=int, default=10)
    parser.add_argument("--lr0", type=float, default=0.0008)
    parser.add_argument("--mosaic", type=float, default=0.0)
    parser.add_argument("--scale", type=float, default=0.3)
    parser.add_argument("--run-name", default="wildtrack_finetune_v2")
    parser.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parent / "results" / "wildtrack_finetune_v2_results.json"),
    )
    arguments = parser.parse_args()
    summary = run_fine_tune(arguments)
    output_path = Path(arguments.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
