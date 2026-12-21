"""Phase 2.3 联调脚本：从 Simulator 拉取三视角图片并上传到正式 Server。"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from PIL import Image

SERVER_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SIMULATOR_URL = "http://127.0.0.1:8000"
DEFAULT_SERVER_URL = "http://127.0.0.1:8001"
MAX_BATCHES = 12


# 获取当前 UTC 毫秒级 ISO 时间字符串
def get_now_iso() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


# 构造 Edge 风格的完整 CapturePacket V1
def build_capture_packet(camera_payload: dict) -> dict:
    metadata = camera_payload["metadata"]
    return {
        "schema_version": "1.0",
        "capture_id": str(uuid.uuid4()),
        "session_id": metadata["session_id"],
        "scene_id": metadata["scene_id"],
        "device_id": camera_payload["device_id"],
        "camera_id": camera_payload["camera_id"],
        "batch_id": metadata["batch_id"],
        "sequence": metadata["sequence"],
        "source": metadata["source"],
        "calibration_id": metadata.get("calibration_id"),
        "captured_at": metadata["captured_at"],
        "sent_at": get_now_iso(),
        "source_frame_id": metadata.get("source_frame_id"),
        "source_timestamp": metadata.get("source_timestamp"),
        "image": {"width": 1, "height": 1, "format": "jpeg"},
    }


# 发送单张图片到 Server 并返回结果与耗时
def upload_to_server(
    client: httpx.Client, server_base_url: str, image_bytes: bytes, packet: dict
) -> tuple[dict, float]:
    with Image.open(io.BytesIO(image_bytes)) as image_file:
        width, height = image_file.size
    packet["image"] = {"width": width, "height": height, "format": "jpeg"}
    started_at = time.perf_counter()
    response = client.post(
        f"{server_base_url}/api/v1/captures",
        files={"image": ("frame.jpg", image_bytes, "image/jpeg")},
        data={"metadata": json.dumps(packet, ensure_ascii=False)},
    )
    elapsed_ms = (time.perf_counter() - started_at) * 1000.0
    response.raise_for_status()
    return response.json(), elapsed_ms


# 拉取当前批次图片并上传，返回本批次每张图片的处理结果
def process_current_batch(
    client: httpx.Client,
    simulator_base_url: str,
    server_base_url: str,
    batch_payload: dict,
) -> list[dict]:
    results: list[dict] = []
    for camera_payload in batch_payload["cameras"]:
        image_response = client.get(f"{simulator_base_url}{camera_payload['image_url']}")
        image_response.raise_for_status()
        image_bytes = image_response.content
        packet = build_capture_packet(camera_payload)
        upload_response, upload_elapsed_ms = upload_to_server(
            client, server_base_url, image_bytes, packet
        )
        image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        detection = upload_response.get("detection") or {}
        results.append(
            {
                "batch_id": packet["batch_id"],
                "camera_id": packet["camera_id"],
                "capture_id": packet["capture_id"],
                "accepted": upload_response.get("accepted"),
                "sha256_match": upload_response.get("sha256") == image_sha256,
                "detection_status": upload_response.get("detection_status"),
                "person_count": detection.get("person_count"),
                "inference_ms": detection.get("inference_ms"),
                "upload_elapsed_ms": round(upload_elapsed_ms, 2),
            }
        )
    return results


# 校验数据库中该会话批次、图片与检测结果完整性
def verify_session_results(
    client: httpx.Client, server_base_url: str, session_id: str
) -> dict:
    captures_response = client.get(
        f"{server_base_url}/api/v1/captures",
        params={"session_id": session_id, "page": 1, "page_size": 200},
    )
    captures_response.raise_for_status()
    captures_payload = captures_response.json()

    detections_response = client.get(
        f"{server_base_url}/api/v1/detections",
        params={"session_id": session_id, "page": 1, "page_size": 200},
    )
    detections_response.raise_for_status()
    detections_payload = detections_response.json()

    batches_response = client.get(
        f"{server_base_url}/api/v1/sessions/{session_id}/batches"
    )
    batches_response.raise_for_status()
    batches_payload = batches_response.json()

    # 逐张回读原图核对 SHA-256 与对象内容一致
    mismatched_capture_ids: list[str] = []
    for photo in captures_payload["items"]:
        image_response = client.get(
            f"{server_base_url}/api/v1/captures/{photo['capture_id']}/image"
        )
        if image_response.status_code != 200:
            mismatched_capture_ids.append(photo["capture_id"])
            continue
        if hashlib.sha256(image_response.content).hexdigest() != photo["sha256"]:
            mismatched_capture_ids.append(photo["capture_id"])

    complete_batches = [batch for batch in batches_payload if batch["complete"]]
    return {
        "photo_total": captures_payload["total"],
        "detection_total": detections_payload["total"],
        "batch_total": len(batches_payload),
        "complete_batch_total": len(complete_batches),
        "mismatched_capture_ids": mismatched_capture_ids,
    }


# 执行 Simulator 到 Server 的多批次联调并输出统计
def main() -> None:
    simulator_base_url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SIMULATOR_URL
    server_base_url = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_SERVER_URL
    session_id = sys.argv[3] if len(sys.argv) > 3 else "SESSION_WILDTRACK"

    upload_results: list[dict] = []
    seen_batch_ids: set[str] = set()
    with httpx.Client(timeout=120.0) as client:
        for _ in range(MAX_BATCHES):
            batch_response = client.get(f"{simulator_base_url}/api/v1/batches/current")
            batch_response.raise_for_status()
            batch_payload = batch_response.json()
            current_batch_id = batch_payload["cameras"][0]["metadata"]["batch_id"]
            if current_batch_id in seen_batch_ids:
                break
            seen_batch_ids.add(current_batch_id)
            upload_results.extend(
                process_current_batch(client, simulator_base_url, server_base_url, batch_payload)
            )
            step_response = client.post(f"{simulator_base_url}/api/v1/control/step")
            step_response.raise_for_status()
            time.sleep(0.2)
        verification = verify_session_results(client, server_base_url, session_id)

    upload_times = [item["upload_elapsed_ms"] for item in upload_results]
    inference_times = [
        item["inference_ms"] for item in upload_results if item["inference_ms"] is not None
    ]
    summary = {
        "simulator_base_url": simulator_base_url,
        "server_base_url": server_base_url,
        "session_id": session_id,
        "batch_count": len(seen_batch_ids),
        "upload_count": len(upload_results),
        "all_accepted": all(item["accepted"] for item in upload_results),
        "all_sha256_match": all(item["sha256_match"] for item in upload_results),
        "all_detection_ok": all(item["detection_status"] == "ok" for item in upload_results),
        "timing_ms": {
            "upload_total_avg": round(sum(upload_times) / len(upload_times), 2),
            "upload_total_max": round(max(upload_times), 2),
            "upload_total_min": round(min(upload_times), 2),
            "inference_avg": round(sum(inference_times) / len(inference_times), 2),
            "inference_max": round(max(inference_times), 2),
            "inference_min": round(min(inference_times), 2),
        },
        "verification": verification,
        "uploads": upload_results,
    }
    output_path = SERVER_ROOT / "data" / "phase23_verification.json"
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "uploads"}, ensure_ascii=False, indent=2))
    print(f"详细结果已保存: {output_path}")


if __name__ == "__main__":
    main()
