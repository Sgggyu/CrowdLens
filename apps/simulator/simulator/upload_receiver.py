"""接收并校验 Edge 回传的测试图像与元数据。"""

from __future__ import annotations

import hashlib
import io
import json
import threading
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image, UnidentifiedImageError

from .time_utils import get_iso_time


# 接收并保存 Edge 上传的测试图像与元数据
class UploadReceiver:
    def __init__(self, receive_root: Path, schema_path: Path) -> None:
        self.receive_root = receive_root
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.validator = Draft202012Validator(schema, format_checker=FormatChecker())
        self.lock = threading.Lock()
        self.records: list[dict[str, Any]] = []

    # 校验上传内容并保存捕获记录
    def receive_upload(self, metadata_json: str, image_bytes: bytes, payload_bytes: int) -> dict[str, Any]:
        # 解析并校验 CapturePacket V1 元数据
        try:
            packet = json.loads(metadata_json)
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail=f"metadata must be valid JSON: {error.msg}") from error
        errors = sorted(self.validator.iter_errors(packet), key=lambda error: list(error.path))
        if errors:
            raise HTTPException(status_code=422, detail={"message": "CapturePacket V1 validation failed", "errors": [error.message for error in errors]})

        # 校验 JPEG 可解码且尺寸与元数据一致
        if not image_bytes:
            raise HTTPException(status_code=422, detail="image must not be empty")
        try:
            with Image.open(io.BytesIO(image_bytes)) as image_file:
                image_file.verify()
            with Image.open(io.BytesIO(image_bytes)) as image_file:
                width, height = image_file.size
                image_format = image_file.format
        except (UnidentifiedImageError, OSError) as error:
            raise HTTPException(status_code=422, detail="image must be a decodable JPEG") from error
        if image_format != "JPEG" or packet["image"] != {"width": width, "height": height, "format": "jpeg"}:
            raise HTTPException(status_code=422, detail="metadata image dimensions and format must match the JPEG")

        # 保存原始上传文件并登记传输记录
        self.receive_root.mkdir(parents=True, exist_ok=True)
        capture_id = packet["capture_id"]
        image_path = self.receive_root / f"{capture_id}.jpg"
        metadata_path = self.receive_root / f"{capture_id}.json"
        image_path.write_bytes(image_bytes)
        metadata_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
        received_at = get_iso_time()
        record = {
            "time": received_at,
            "direction": "edge-to-pc",
            "protocol": "HTTP multipart",
            "device_id": packet["device_id"],
            "camera_id": packet["camera_id"],
            "batch_id": packet["batch_id"],
            "capture_id": capture_id,
            "image_bytes": len(image_bytes),
            "payload_bytes": payload_bytes,
            "duration_ms": None,
            "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "status": "accepted",
        }
        with self.lock:
            self.records.insert(0, record)
            del self.records[200:]
        return {
            "capture_id": capture_id,
            "accepted": True,
            "received_at": received_at,
            "image_bytes": len(image_bytes),
            "sha256": record["sha256"],
        }

    # 返回最近的传输记录
    def get_records(self) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.records)

    # 返回传输记录数量
    def get_record_count(self) -> int:
        with self.lock:
            return len(self.records)
