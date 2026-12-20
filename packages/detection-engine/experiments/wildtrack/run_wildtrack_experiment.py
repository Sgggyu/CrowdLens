"""运行 WILDTRACK C2/C5/C6 人体检测精度、性能与内存实验。"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from crowdlens_detection import DetectionContext, DetectionEngine, InferenceConfig
from crowdlens_detection.engine import (
    DEFAULT_WEIGHTS_PATH,
    configure_ultralytics_environment,
    get_weight_file_sha256,
)
from crowdlens_detection.image_input import load_image_array
from crowdlens_detection.visualization import draw_detection_boxes

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_ROOT = REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset"
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parent / "results" / "wildtrack_yolov8n_results.json"
)
DEFAULT_FRAME_INDICES = (150, 170, 325, 350, 785, 895, 910, 935, 1560, 1820)
DEFAULT_CONFIDENCES = (0.15, 0.25, 0.40, 0.50, 0.60, 0.70)
VIEW_SPECS = (
    {"view_key": "c2", "directory": "C2", "view_num": 1, "camera_id": "CAM_002"},
    {"view_key": "c5", "directory": "C5", "view_num": 4, "camera_id": "CAM_005"},
    {"view_key": "c6", "directory": "C6", "view_num": 5, "camera_id": "CAM_006"},
)
MATCH_IOU_THRESHOLD = 0.5


# 读取当前进程驻留内存（MB）
def get_current_rss_mb() -> float:
    status_path = Path("/proc/self/status")
    if not status_path.is_file():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024.0
    return 0.0


# 读取进程峰值内存（MB）
def get_peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


# 获取 CPU 型号摘要
def get_cpu_model() -> str:
    cpuinfo_path = Path("/proc/cpuinfo")
    if cpuinfo_path.is_file():
        for line in cpuinfo_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


# 收集实验运行环境信息
def collect_environment_info(weights_path: Path) -> dict[str, object]:
    import cv2 as cv2_module
    import torch
    import ultralytics
    from importlib.metadata import metadata, version

    return {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cpu": get_cpu_model(),
        "cpu_count": os.cpu_count(),
        "memory_mb": round(
            os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 * 1024), 1
        ),
        "gpu_available": bool(torch.cuda.is_available()),
        "torch_version": torch.__version__,
        "torch_threads": torch.get_num_threads(),
        "torchvision_version": version("torchvision"),
        "ultralytics_version": ultralytics.__version__,
        "ultralytics_license": metadata("ultralytics").get("License", "unknown"),
        "numpy_version": np.__version__,
        "opencv_version": cv2_module.__version__,
        "weights_path": str(weights_path),
        "weights_size_bytes": weights_path.stat().st_size,
        "weights_sha256": get_weight_file_sha256(weights_path),
        "weights_source": (
            "https://hf-mirror.com/Ultralytics/YOLOv8/resolve/main/yolov8n.pt "
            "(HuggingFace Ultralytics/YOLOv8)"
        ),
    }


# 读取指定视角的可见人员标注框并排除不可见人员
def load_visible_ground_truth_boxes(
    annotation_path: Path, view_num: int
) -> tuple[list[tuple[float, float, float, float]], int]:
    records = json.loads(annotation_path.read_text(encoding="utf-8"))
    visible_boxes: list[tuple[float, float, float, float]] = []
    invisible_count = 0
    for record in records:
        view = next(
            (item for item in record["views"] if item["viewNum"] == view_num),
            None,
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
            invisible_count += 1
            continue
        visible_boxes.append((xmin, ymin, xmax, ymax))
    return visible_boxes, invisible_count


# 计算两个 xyxy 框的交并比
def calculate_box_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    intersection_x1 = max(box_a[0], box_b[0])
    intersection_y1 = max(box_a[1], box_b[1])
    intersection_x2 = min(box_a[2], box_b[2])
    intersection_y2 = min(box_a[3], box_b[3])
    intersection_width = max(0.0, intersection_x2 - intersection_x1)
    intersection_height = max(0.0, intersection_y2 - intersection_y1)
    intersection_area = intersection_width * intersection_height
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union_area = area_a + area_b - intersection_area
    if union_area <= 0:
        return 0.0
    return intersection_area / union_area


# 按置信度贪心匹配预测框与真实框，返回 TP/FP/FN
def match_detection_boxes(
    predicted_boxes: list[tuple[float, float, float, float, float]],
    ground_truth_boxes: list[tuple[float, float, float, float]],
) -> tuple[int, int, int]:
    matched_ground_truth: set[int] = set()
    true_positive_count = 0
    for predicted_box in sorted(predicted_boxes, key=lambda item: item[4], reverse=True):
        best_index = None
        best_iou = MATCH_IOU_THRESHOLD
        for index, truth_box in enumerate(ground_truth_boxes):
            if index in matched_ground_truth:
                continue
            overlap = calculate_box_iou(predicted_box[:4], truth_box)
            if overlap >= best_iou:
                best_iou = overlap
                best_index = index
        if best_index is not None:
            matched_ground_truth.add(best_index)
            true_positive_count += 1

    false_positive_count = len(predicted_boxes) - true_positive_count
    false_negative_count = len(ground_truth_boxes) - true_positive_count
    return true_positive_count, false_positive_count, false_negative_count


# 构建所选帧与视角的实验图片清单
def build_image_records(
    data_root: Path, frame_indices: tuple[int, ...]
) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for frame_index in frame_indices:
        annotation_path = data_root / "annotations_positions" / f"{frame_index:08d}.json"
        if not annotation_path.is_file():
            raise FileNotFoundError(f"缺少标注文件: {annotation_path}")
        for view_spec in VIEW_SPECS:
            image_path = (
                data_root
                / "Image_subsets"
                / str(view_spec["directory"])
                / f"{frame_index:08d}.png"
            )
            if not image_path.is_file():
                raise FileNotFoundError(f"缺少实验图片: {image_path}")
            records.append(
                {
                    "frame_index": frame_index,
                    "view_key": view_spec["view_key"],
                    "view_num": view_spec["view_num"],
                    "camera_id": view_spec["camera_id"],
                    "image_path": image_path,
                    "annotation_path": annotation_path,
                }
            )
    return records


# 统计所选实验样本的密度、框尺寸与重叠情况
def build_dataset_summary(image_records: list[dict[str, object]]) -> dict[str, object]:
    per_view_counts: dict[str, list[int]] = {
        str(spec["view_key"]): [] for spec in VIEW_SPECS
    }
    box_heights: list[float] = []
    overlapping_box_count = 0
    total_visible_boxes = 0
    total_invisible_boxes = 0
    image_summaries: list[dict[str, object]] = []

    for record in image_records:
        ground_truth_boxes, invisible_count = load_visible_ground_truth_boxes(
            Path(record["annotation_path"]), int(record["view_num"])
        )
        view_key = str(record["view_key"])
        per_view_counts[view_key].append(len(ground_truth_boxes))
        total_visible_boxes += len(ground_truth_boxes)
        total_invisible_boxes += invisible_count

        heights = [box[3] - box[1] for box in ground_truth_boxes]
        box_heights.extend(heights)
        overlap_count_for_image = 0
        for first_index in range(len(ground_truth_boxes)):
            overlaps_other = False
            for second_index in range(first_index + 1, len(ground_truth_boxes)):
                if (
                    calculate_box_iou(
                        ground_truth_boxes[first_index],
                        ground_truth_boxes[second_index],
                    )
                    > 0.1
                ):
                    overlaps_other = True
                    break
            if overlaps_other:
                overlap_count_for_image += 1
        overlapping_box_count += overlap_count_for_image
        image_summaries.append(
            {
                "frame_index": record["frame_index"],
                "view": view_key,
                "gt_count": len(ground_truth_boxes),
                "mean_box_height_px": round(float(np.mean(heights)), 2)
                if heights
                else 0.0,
                "min_box_height_px": round(float(np.min(heights)), 2)
                if heights
                else 0.0,
            }
        )

    all_counts = [
        summary["gt_count"]
        for summary in image_summaries
    ]
    return {
        "image_count": len(image_records),
        "frame_indices": sorted({int(record["frame_index"]) for record in image_records}),
        "views": [spec["view_key"] for spec in VIEW_SPECS],
        "total_visible_gt_boxes": total_visible_boxes,
        "total_invisible_gt_boxes": total_invisible_boxes,
        "gt_count_min": int(min(all_counts)),
        "gt_count_max": int(max(all_counts)),
        "gt_count_mean": round(float(np.mean(all_counts)), 2),
        "per_view_gt_count": {
            view_key: {
                "min": int(min(counts)),
                "max": int(max(counts)),
                "mean": round(float(np.mean(counts)), 2),
            }
            for view_key, counts in per_view_counts.items()
        },
        "box_height_px": {
            "min": round(float(np.min(box_heights)), 2),
            "p10": round(float(np.percentile(box_heights, 10)), 2),
            "median": round(float(np.median(box_heights)), 2),
            "mean": round(float(np.mean(box_heights)), 2),
            "max": round(float(np.max(box_heights)), 2),
            "count_under_120px": int(sum(1 for height in box_heights if height < 120)),
        },
        "gt_boxes_overlapping_other_iou_gt_0.1": overlapping_box_count,
        "image_summaries": image_summaries,
    }


# 在指定置信度下执行精度评估并返回汇总结果
def evaluate_confidence_threshold(
    image_records: list[dict[str, object]],
    weights_path: Path,
    confidence: float,
    default_config: InferenceConfig,
) -> dict[str, object]:
    config = InferenceConfig(
        confidence=confidence,
        iou=default_config.iou,
        imgsz=default_config.imgsz,
        max_det=default_config.max_det,
        agnostic_nms=default_config.agnostic_nms,
        device=default_config.device,
    )
    engine = DetectionEngine(model_path=weights_path, config=config)

    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_gt = 0
    total_predicted = 0
    count_absolute_errors: list[int] = []
    count_signed_errors: list[int] = []
    per_view: dict[str, dict[str, object]] = {}
    failure_cases: list[dict[str, object]] = []

    # 逐张检测并立即匹配标注，避免累积图像与预测对象
    for record in image_records:
        annotation_boxes, _ = load_visible_ground_truth_boxes(
            Path(record["annotation_path"]), int(record["view_num"])
        )
        result = engine.detect(
            record["image_path"],
            DetectionContext(
                capture_id=f"WILDTRACK_{record['frame_index']:08d}_{record['view_key']}",
                camera_id=str(record["camera_id"]),
            ),
        )
        predicted_boxes = [
            (box.x1, box.y1, box.x2, box.y2, box.confidence) for box in result.boxes
        ]
        true_positive_count, false_positive_count, false_negative_count = (
            match_detection_boxes(predicted_boxes, annotation_boxes)
        )
        gt_count = len(annotation_boxes)
        predicted_count = result.person_count
        absolute_error = abs(predicted_count - gt_count)
        signed_error = predicted_count - gt_count
        count_absolute_errors.append(absolute_error)
        count_signed_errors.append(signed_error)
        total_tp += true_positive_count
        total_fp += false_positive_count
        total_fn += false_negative_count
        total_gt += gt_count
        total_predicted += predicted_count

        view_key = str(record["view_key"])
        view_stats = per_view.setdefault(
            view_key,
            {
                "image_count": 0,
                "total_gt": 0,
                "total_predicted": 0,
                "tp": 0,
                "fp": 0,
                "fn": 0,
                "count_absolute_errors": [],
            },
        )
        view_stats["image_count"] += 1
        view_stats["total_gt"] += gt_count
        view_stats["total_predicted"] += predicted_count
        view_stats["tp"] += true_positive_count
        view_stats["fp"] += false_positive_count
        view_stats["fn"] += false_negative_count
        view_stats["count_absolute_errors"].append(absolute_error)

        failure_cases.append(
            {
                "frame_index": record["frame_index"],
                "view": view_key,
                "gt_count": gt_count,
                "predicted_count": predicted_count,
                "absolute_error": absolute_error,
                "signed_error": signed_error,
                "tp": true_positive_count,
                "fp": false_positive_count,
                "fn": false_negative_count,
            }
        )

    precision = (
        total_tp / (total_tp + total_fp) if total_tp + total_fp > 0 else 0.0
    )
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn > 0 else 0.0
    f1_score = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )

    per_view_summary = {}
    for view_key, stats in per_view.items():
        view_precision = (
            stats["tp"] / (stats["tp"] + stats["fp"])
            if stats["tp"] + stats["fp"] > 0
            else 0.0
        )
        view_recall = (
            stats["tp"] / (stats["tp"] + stats["fn"])
            if stats["tp"] + stats["fn"] > 0
            else 0.0
        )
        per_view_summary[view_key] = {
            "image_count": stats["image_count"],
            "total_gt": stats["total_gt"],
            "total_predicted": stats["total_predicted"],
            "tp": stats["tp"],
            "fp": stats["fp"],
            "fn": stats["fn"],
            "precision": round(view_precision, 4),
            "recall": round(view_recall, 4),
            "count_mae": round(
                float(np.mean(stats["count_absolute_errors"])), 4
            ),
        }

    failure_cases.sort(
        key=lambda item: (item["absolute_error"], item["fp"] + item["fn"]),
        reverse=True,
    )
    del engine
    gc.collect()

    return {
        "confidence": confidence,
        "iou": config.iou,
        "imgsz": config.imgsz,
        "max_det": config.max_det,
        "device": config.device,
        "image_count": len(image_records),
        "total_gt": total_gt,
        "total_predicted": total_predicted,
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1_score, 4),
        "count_mae": round(float(np.mean(count_absolute_errors)), 4),
        "count_bias": round(float(np.mean(count_signed_errors)), 4),
        "per_view": per_view_summary,
        "worst_cases": failure_cases[:8],
    }


# 测量冷启动、稳定推理耗时与批量内存趋势
def run_benchmark(
    image_records: list[dict[str, object]],
    weights_path: Path,
    default_config: InferenceConfig,
) -> dict[str, object]:
    baseline_rss_mb = get_current_rss_mb()
    started_at = time.perf_counter()
    engine = DetectionEngine(model_path=weights_path, config=default_config)
    cold_start_ms = (time.perf_counter() - started_at) * 1000.0
    rss_after_model_load_mb = get_current_rss_mb()

    # 首张图片作为预热，单独记录首次推理耗时
    first_record = image_records[0]
    first_started_at = time.perf_counter()
    first_result = engine.detect(
        first_record["image_path"],
        DetectionContext(camera_id=str(first_record["camera_id"])),
    )
    first_inference_ms = (time.perf_counter() - first_started_at) * 1000.0
    del first_result

    # 流式处理全部图片，按固定间隔采样 RSS
    inference_ms_values: list[float] = []
    rss_samples: list[dict[str, object]] = []
    batch_started_at = time.perf_counter()

    def create_items():
        for record in image_records:
            yield record["image_path"], DetectionContext(
                camera_id=str(record["camera_id"])
            )

    batch_rss_start_mb = get_current_rss_mb()
    observed_rss_values = [batch_rss_start_mb]
    for index, result in enumerate(engine.detect_batch(create_items()), start=1):
        inference_ms_values.append(result.inference_ms)
        if index % 5 == 0 or index == len(image_records):
            current_rss_mb = get_current_rss_mb()
            observed_rss_values.append(current_rss_mb)
            rss_samples.append(
                {
                    "processed": index,
                    "rss_mb": round(current_rss_mb, 2),
                }
            )
    batch_wall_ms = (time.perf_counter() - batch_started_at) * 1000.0
    batch_rss_end_mb = get_current_rss_mb()
    observed_rss_values.append(batch_rss_end_mb)
    peak_rss_mb = max(get_peak_rss_mb(), max(observed_rss_values))

    return {
        "cold_start_ms": round(cold_start_ms, 2),
        "baseline_rss_mb": round(baseline_rss_mb, 2),
        "rss_after_model_load_mb": round(rss_after_model_load_mb, 2),
        "first_inference_ms": round(first_inference_ms, 2),
        "batch_image_count": len(image_records),
        "batch_wall_ms": round(batch_wall_ms, 2),
        "batch_mean_wall_ms_per_image": round(
            batch_wall_ms / len(image_records), 2
        ),
        "inference_ms": {
            "mean": round(float(np.mean(inference_ms_values)), 2),
            "median": round(float(np.median(inference_ms_values)), 2),
            "min": round(float(np.min(inference_ms_values)), 2),
            "max": round(float(np.max(inference_ms_values)), 2),
        },
        "batch_rss_start_mb": round(batch_rss_start_mb, 2),
        "batch_rss_end_mb": round(batch_rss_end_mb, 2),
        "batch_rss_peak_mb": round(peak_rss_mb, 2),
        "batch_rss_samples": rss_samples,
    }


# 为代表性帧生成检测框可视化图片（明确由 Demo 调用保存）
def generate_visualizations(
    data_root: Path,
    weights_path: Path,
    default_config: InferenceConfig,
    output_dir: Path,
    visualization_targets: list[tuple[str, int]],
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    engine = DetectionEngine(model_path=weights_path, config=default_config)
    saved_paths: list[str] = []
    for directory, frame_index in visualization_targets:
        image_path = (
            data_root / "Image_subsets" / directory / f"{frame_index:08d}.png"
        )
        if not image_path.is_file():
            continue
        image_array = load_image_array(image_path)
        camera_id = next(
            (
                spec["camera_id"]
                for spec in VIEW_SPECS
                if spec["directory"] == directory
            ),
            None,
        )
        result = engine.detect(image_array, DetectionContext(camera_id=camera_id))
        visualized = draw_detection_boxes(image_array, result)
        output_path = output_dir / f"{directory}_{frame_index:08d}_detection.png"
        cv2.imwrite(str(output_path), visualized)
        saved_paths.append(str(output_path))
    return saved_paths


# 解析命令行参数并运行完整实验
def main() -> None:
    parser = argparse.ArgumentParser(description="WILDTRACK YOLOv8n 检测实验。")
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS_PATH)
    parser.add_argument(
        "--frames", type=int, nargs="+", default=list(DEFAULT_FRAME_INDICES)
    )
    parser.add_argument(
        "--confidences", type=float, nargs="+", default=list(DEFAULT_CONFIDENCES)
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--visualize-dir", type=Path, default=None)
    arguments = parser.parse_args()
    configure_ultralytics_environment()

    default_config = InferenceConfig()
    if not arguments.weights.is_file():
        raise SystemExit(f"模型权重不存在: {arguments.weights}")
    image_records = build_image_records(arguments.data_root, tuple(arguments.frames))

    environment = collect_environment_info(arguments.weights)
    print(
        f"环境: {environment['cpu']} cpus={environment['cpu_count']} "
        f"torch={environment['torch_version']} gpu={environment['gpu_available']}"
    )
    dataset_summary = build_dataset_summary(image_records)
    print(
        f"样本: images={dataset_summary['image_count']} "
        f"gt_min={dataset_summary['gt_count_min']} "
        f"gt_max={dataset_summary['gt_count_max']} "
        f"gt_mean={dataset_summary['gt_count_mean']}"
    )

    benchmark = run_benchmark(image_records, arguments.weights, default_config)
    print(
        f"性能: cold_start={benchmark['cold_start_ms']}ms "
        f"infer_mean={benchmark['inference_ms']['mean']}ms "
        f"batch_peak_rss={benchmark['batch_rss_peak_mb']}MB"
    )

    threshold_results = []
    for confidence in arguments.confidences:
        threshold_result = evaluate_confidence_threshold(
            image_records,
            arguments.weights,
            confidence,
            default_config,
        )
        threshold_results.append(threshold_result)
        print(
            f"confidence={confidence:.2f} mae={threshold_result['count_mae']} "
            f"precision={threshold_result['precision']} "
            f"recall={threshold_result['recall']} f1={threshold_result['f1']}"
        )

    visualizations: list[str] = []
    if arguments.visualize_dir is not None:
        visualizations = generate_visualizations(
            arguments.data_root,
            arguments.weights,
            default_config,
            arguments.visualize_dir,
            [("C2", 325), ("C5", 895), ("C6", 935)],
        )

    results = {
        "environment": environment,
        "default_inference_config": default_config.to_dict(),
        "dataset_summary": dataset_summary,
        "benchmark": benchmark,
        "threshold_results": threshold_results,
        "visualizations": visualizations,
    }
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"结果已写入: {arguments.output}")


if __name__ == "__main__":
    main()
