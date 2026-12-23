"""通过正式接口触发 WILDTRACK 批次融合并核对融合结果与标注误差。"""

from __future__ import annotations

import argparse
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path
from statistics import mean

SERVER_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = SERVER_ROOT.parents[1]
DEFAULT_ANNOTATION_ROOT = (
    REPOSITORY_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "annotations_positions"
)
DEFAULT_OUTPUT_PATH = SERVER_ROOT / "data" / "phase3_verification.json"
LOCALIZATION_MATCH_RADIUS_M = 2.0


# 发送 GET 请求并解析 JSON
def request_json(url: str):
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


# 发送 POST 请求并解析 JSON（允许空请求体）
def post_json(url: str, payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else b""
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"POST {url} 失败 {error.code}: {detail}") from error


# 读取 WILDTRACK 标注中的有效人员地面坐标
def load_ground_truth_positions(annotation_path: Path) -> list[tuple[float, float]]:
    records = json.loads(annotation_path.read_text(encoding="utf-8"))
    positions = []
    for record in records:
        position_id = record.get("positionID", -1)
        if position_id is None or position_id < 0:
            continue
        x_m = -3.0 + 0.025 * (position_id % 480)
        y_m = -9.0 + 0.025 * (position_id // 480)
        positions.append((x_m, y_m))
    return positions


# 将融合位置与标注位置按最近邻半径匹配并统计定位误差
def match_fused_positions(
    fused_positions: list[dict], ground_truth: list[tuple[float, float]]
) -> tuple[int, list[float]]:
    used_indexes: set[int] = set()
    matched_count = 0
    localization_errors: list[float] = []
    for position in fused_positions:
        x_m = float(position["x_m"])
        y_m = float(position["y_m"])
        best_index = None
        best_distance = LOCALIZATION_MATCH_RADIUS_M
        for index, (ground_x, ground_y) in enumerate(ground_truth):
            if index in used_indexes:
                continue
            distance = math.hypot(x_m - ground_x, y_m - ground_y)
            if distance < best_distance:
                best_distance = distance
                best_index = index
        if best_index is not None:
            used_indexes.add(best_index)
            matched_count += 1
            localization_errors.append(best_distance)
    return matched_count, localization_errors


# 轮询融合任务直到结束
def wait_for_fusion_task(base_url: str, task_id: str, timeout_seconds: float = 60.0) -> dict:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        task = request_json(f"{base_url}/api/v1/fusion/tasks/{task_id}")
        if task["status"] in ("succeeded", "failed"):
            return task
        time.sleep(0.1)
    raise TimeoutError(f"融合任务超时: {task_id}")


# 对会话内全部完整批次触发融合并核对结果
def verify_fusion(
    base_url: str,
    scene_id: str,
    session_id: str,
    annotation_root: Path,
) -> dict:
    batches = request_json(f"{base_url}/api/v1/sessions/{session_id}/batches")
    complete_batches = [batch for batch in batches if batch["complete"]]
    batch_items = []
    all_localization_errors: list[float] = []
    count_errors: list[int] = []
    precision_values: list[float] = []
    recall_values: list[float] = []

    for batch in complete_batches:
        task = post_json(
            f"{base_url}/api/v1/sessions/{session_id}/batches/{batch['batch_id']}/fusion"
        )
        task_result = wait_for_fusion_task(base_url, task["task_id"])
        if task_result["status"] != "succeeded":
            raise RuntimeError(
                f"融合任务失败 {batch['batch_id']}: {task_result.get('error')}"
            )
        fusion = task_result["result"]["fusion"]
        grid = fusion["density_grid"]
        cell_area = float(grid["cell_size_m"]) ** 2
        grid_integral = sum(sum(row) for row in grid["values"]) * cell_area
        if abs(grid_integral - fusion["person_count"]) > 1e-5:
            raise AssertionError(
                f"密度网格积分不一致 {batch['batch_id']}: {grid_integral} != {fusion['person_count']}"
            )

        # 与 WILDTRACK 标注位置对比并统计单个批次误差
        frame_id = str(batch["batch_id"]).split("_")[-1]
        annotation_path = annotation_root / f"{int(frame_id):08d}.json"
        ground_truth = (
            load_ground_truth_positions(annotation_path)
            if annotation_path.is_file()
            else []
        )
        matched_count, localization_errors = match_fused_positions(
            fusion["fused_positions"], ground_truth
        )
        count_error = fusion["person_count"] - len(ground_truth)
        if ground_truth:
            count_errors.append(count_error)
            precision_values.append(
                matched_count / fusion["person_count"]
                if fusion["person_count"]
                else 0.0
            )
            recall_values.append(matched_count / len(ground_truth))
        all_localization_errors.extend(localization_errors)
        batch_items.append(
            {
                "session_id": session_id,
                "batch_id": batch["batch_id"],
                "fusion_id": fusion["fusion_id"],
                "person_count": fusion["person_count"],
                "ground_truth_count": len(ground_truth),
                "matched_count": matched_count,
                "mean_localization_error_m": (
                    round(mean(localization_errors), 4)
                    if localization_errors
                    else None
                ),
                "grid_integral": round(grid_integral, 6),
                "coverage_cells": sum(
                    1 for row in fusion["coverage_mask"] for value in row if value
                ),
                "total_cells": int(grid["rows"]) * int(grid["cols"]),
                "valid_camera_ids": fusion["metadata"].get("valid_camera_ids", []),
                "warnings": fusion["metadata"].get("warnings", []),
                "server_fusion_ms": fusion["metadata"].get("server_fusion_ms"),
            }
        )

    return {
        "base_url": base_url,
        "scene_id": scene_id,
        "session_id": session_id,
        "batch_count": len(batch_items),
        "fusion_success_count": len(batch_items),
        "count_mae": round(mean(abs(error) for error in count_errors), 4)
        if count_errors
        else None,
        "count_bias": round(mean(count_errors), 4) if count_errors else None,
        "position_precision": round(mean(precision_values), 4)
        if precision_values
        else None,
        "position_recall": round(mean(recall_values), 4) if recall_values else None,
        "mean_localization_error_m": round(mean(all_localization_errors), 4)
        if all_localization_errors
        else None,
        "grid_integral_all_match": True,
        "batches": batch_items,
    }


# 解析命令行参数并执行验证
def main() -> None:
    parser = argparse.ArgumentParser(description="验证 Phase 3 批次融合接口与 WILDTRACK 结果。")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--scene-id", default="SCENE_ETH")
    parser.add_argument("--session-id", default="SESSION_WILDTRACK")
    parser.add_argument("--annotation-root", default=str(DEFAULT_ANNOTATION_ROOT))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_PATH))
    arguments = parser.parse_args()

    summary = verify_fusion(
        arguments.base_url.rstrip("/"),
        arguments.scene_id,
        arguments.session_id,
        Path(arguments.annotation_root),
    )
    output_path = Path(arguments.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"融合批次 {summary['fusion_success_count']}/{summary['batch_count']}，"
        f"人数 MAE={summary['count_mae']}，定位平均误差={summary['mean_localization_error_m']} m，"
        f"位置精确率={summary['position_precision']}，位置召回率={summary['position_recall']}"
    )


if __name__ == "__main__":
    main()
