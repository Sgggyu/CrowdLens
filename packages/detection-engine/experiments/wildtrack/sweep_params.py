"""扫描 YOLO 推理参数（imgsz、iou 与置信度阈值）对 WILDTRACK 指标的影响。"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from crowdlens_detection.engine import configure_ultralytics_environment, load_yolo_model
from crowdlens_detection.image_input import load_image_array

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_ROOT = REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset"
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parent / "results" / "wildtrack_param_sweep.json"
)
DEFAULT_FRAME_INDICES = (150, 170, 325, 350, 785, 895, 910, 935, 1560, 1820)
VIEW_SPECS = (
    {"view_key": "c2", "directory": "C2", "view_num": 1, "camera_id": "CAM_002"},
    {"view_key": "c5", "directory": "C5", "view_num": 4, "camera_id": "CAM_005"},
    {"view_key": "c6", "directory": "C6", "view_num": 5, "camera_id": "CAM_006"},
)
MATCH_IOU_THRESHOLD = 0.5
CONFIDENCE_THRESHOLDS = (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50)


# 读取指定视角的可见人员标注框
def load_visible_ground_truth_boxes(annotation_path: Path, view_num: int):
    records = json.loads(annotation_path.read_text(encoding="utf-8"))
    visible_boxes = []
    for record in records:
        view = next(
            (item for item in record["views"] if item["viewNum"] == view_num), None
        )
        if view is None:
            continue
        xmin, xmax, ymin, ymax = (
            float(view["xmin"]),
            float(view["xmax"]),
            float(view["ymin"]),
            float(view["ymax"]),
        )
        if xmin < 0 or ymin < 0 or xmax <= xmin or ymax <= ymin:
            continue
        visible_boxes.append((xmin, ymin, xmax, ymax))
    return visible_boxes


# 计算两个 xyxy 框的交并比
def calculate_box_iou(box_a, box_b) -> float:
    x1 = max(box_a[0], box_b[0])
    y1 = max(box_a[1], box_b[1])
    x2 = min(box_a[2], box_b[2])
    y2 = min(box_a[3], box_b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


# 按置信度贪心匹配预测框与真实框
def match_detection_boxes(predicted_boxes, ground_truth_boxes):
    matched = set()
    true_positive = 0
    for predicted in sorted(predicted_boxes, key=lambda item: item[4], reverse=True):
        best_index = None
        best_iou = MATCH_IOU_THRESHOLD
        for index, truth in enumerate(ground_truth_boxes):
            if index in matched:
                continue
            overlap = calculate_box_iou(predicted[:4], truth)
            if overlap >= best_iou:
                best_iou = overlap
                best_index = index
        if best_index is not None:
            matched.add(best_index)
            true_positive += 1
    return true_positive, len(predicted_boxes) - true_positive, len(ground_truth_boxes) - true_positive


# 构建实验图片与标注清单
def build_image_records(data_root: Path, frame_indices):
    records = []
    for frame_index in frame_indices:
        annotation_path = data_root / "annotations_positions" / f"{frame_index:08d}.json"
        for view_spec in VIEW_SPECS:
            image_path = (
                data_root
                / "Image_subsets"
                / str(view_spec["directory"])
                / f"{frame_index:08d}.png"
            )
            if not annotation_path.is_file() or not image_path.is_file():
                raise FileNotFoundError(f"缺少实验数据: {image_path} / {annotation_path}")
            records.append(
                {
                    "frame_index": frame_index,
                    "view_key": view_spec["view_key"],
                    "view_num": view_spec["view_num"],
                    "image_path": image_path,
                    "annotation_path": annotation_path,
                    "ground_truth": load_visible_ground_truth_boxes(
                        annotation_path, view_spec["view_num"]
                    ),
                }
            )
    return records


# 对单个 (imgsz, iou) 模型预测结果按置信度阈值计算指标
def evaluate_predictions(records, predictions_by_index, confidence_threshold):
    totals = {
        "tp": 0,
        "fp": 0,
        "fn": 0,
        "predicted": 0,
        "gt": 0,
        "abs_count_error": 0.0,
        "signed_count_error": 0.0,
    }
    per_view = {}
    for view_spec in VIEW_SPECS:
        per_view[view_spec["view_key"]] = {
            "tp": 0,
            "fp": 0,
            "fn": 0,
            "predicted": 0,
            "gt": 0,
            "abs_count_error": 0.0,
        }
    for index, record in enumerate(records):
        prediction = predictions_by_index[index]
        filtered = [
            (box["x1"], box["y1"], box["x2"], box["y2"], box["confidence"])
            for box in prediction["boxes"]
            if box["confidence"] >= confidence_threshold
        ]
        tp, fp, fn = match_detection_boxes(filtered, record["ground_truth"])
        gt_count = len(record["ground_truth"])
        predicted_count = len(filtered)
        signed = predicted_count - gt_count
        totals["tp"] += tp
        totals["fp"] += fp
        totals["fn"] += fn
        totals["predicted"] += predicted_count
        totals["gt"] += gt_count
        totals["abs_count_error"] += abs(signed)
        totals["signed_count_error"] += signed
        view_bucket = per_view[record["view_key"]]
        view_bucket["tp"] += tp
        view_bucket["fp"] += fp
        view_bucket["fn"] += fn
        view_bucket["predicted"] += predicted_count
        view_bucket["gt"] += gt_count
        view_bucket["abs_count_error"] += abs(signed)
    image_count = len(records)
    precision = totals["tp"] / totals["predicted"] if totals["predicted"] else 0.0
    recall = totals["tp"] / totals["gt"] if totals["gt"] else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "confidence": confidence_threshold,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "count_mae": round(totals["abs_count_error"] / image_count, 4),
        "count_bias": round(totals["signed_count_error"] / image_count, 4),
        "total_predicted": totals["predicted"],
        "total_gt": totals["gt"],
        "per_view": {
            key: {
                "precision": round(bucket["tp"] / bucket["predicted"], 4)
                if bucket["predicted"]
                else 0.0,
                "recall": round(bucket["tp"] / bucket["gt"], 4) if bucket["gt"] else 0.0,
                "count_mae": round(bucket["abs_count_error"] / (image_count / len(VIEW_SPECS)), 4),
            }
            for key, bucket in per_view.items()
        },
    }


# 主流程：按 (imgsz, iou) 推理一次，再离线扫描置信度阈值
def run_sweep(args) -> dict:
    configure_ultralytics_environment()
    weights_path = Path(args.weights).expanduser().resolve()
    data_root = Path(args.data_root).expanduser().resolve()
    records = build_image_records(data_root, tuple(args.frames))
    images = [load_image_array(record["image_path"]) for record in records]
    model = load_yolo_model(weights_path)
    results = []
    for imgsz in args.imgsz:
        for iou in args.iou:
            predictions = []
            inference_times = []
            for image_array in images:
                started = time.perf_counter()
                predictions_raw = model.predict(
                    source=image_array,
                    conf=0.05,
                    iou=iou,
                    imgsz=imgsz,
                    max_det=1000,
                    classes=[0],
                    agnostic_nms=False,
                    device="cpu",
                    verbose=False,
                )
                inference_times.append((time.perf_counter() - started) * 1000.0)
                boxes = []
                prediction_boxes = predictions_raw[0].boxes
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
                del predictions_raw
            for threshold in CONFIDENCE_THRESHOLDS:
                metrics = evaluate_predictions(records, predictions, threshold)
                metrics.update(
                    {
                        "imgsz": imgsz,
                        "iou": iou,
                        "weights": weights_path.name,
                        "inference_ms_mean": round(float(np.mean(inference_times)), 2),
                        "inference_ms_max": round(float(np.max(inference_times)), 2),
                    }
                )
                results.append(metrics)
            print(
                f"imgsz={imgsz} iou={iou} done, mean inference {np.mean(inference_times):.1f} ms",
                flush=True,
            )
    best_f1 = max(results, key=lambda item: item["f1"])
    best_mae = min(results, key=lambda item: item["count_mae"])
    return {
        "weights": str(weights_path),
        "weights_sha256_prefix": args.weights,
        "confidence_thresholds": list(CONFIDENCE_THRESHOLDS),
        "results": results,
        "best_by_f1": best_f1,
        "best_by_count_mae": best_mae,
    }


# 解析命令行参数
def main() -> None:
    parser = argparse.ArgumentParser(description="扫描 YOLO 参数组合在 WILDTRACK 30 张图上的指标。")
    parser.add_argument("--weights", default=str(
        REPOSITORY_ROOT / "packages" / "detection-engine" / "weights" / "yolov8n.pt"
    ))
    parser.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_PATH))
    parser.add_argument("--frames", type=int, nargs="+", default=list(DEFAULT_FRAME_INDICES))
    parser.add_argument("--imgsz", type=int, nargs="+", default=[640, 960, 1280])
    parser.add_argument("--iou", type=float, nargs="+", default=[0.45, 0.55, 0.65])
    arguments = parser.parse_args()
    summary = run_sweep(arguments)
    output_path = Path(arguments.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("BEST_F1", json.dumps(summary["best_by_f1"], ensure_ascii=False))
    print("BEST_MAE", json.dumps(summary["best_by_count_mae"], ensure_ascii=False))


if __name__ == "__main__":
    main()
