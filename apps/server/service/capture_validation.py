"""上传元数据与 JPEG 内容校验。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image, UnidentifiedImageError

from config import DEFAULT_CAPTURE_SCHEMA_PATH
from service.errors import ServiceError

IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
READ_CHUNK_BYTES = 1024 * 1024
_SCHEMA_VALIDATOR_CACHE: dict[Path, Draft202012Validator] = {}


# 保存校验通过的临时图片文件与校验结果
@dataclass
class ValidatedUpload:
    temp_path: Path
    size_bytes: int
    sha256: str
    width: int
    height: int
    format: str


# 获取或创建 CapturePacket V1 JSON Schema 校验器
def get_schema_validator(schema_path: Path | None = None) -> Draft202012Validator:
    resolved_path = schema_path or DEFAULT_CAPTURE_SCHEMA_PATH
    validator = _SCHEMA_VALIDATOR_CACHE.get(resolved_path)
    if validator is None:
        schema = json.loads(resolved_path.read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        _SCHEMA_VALIDATOR_CACHE[resolved_path] = validator
    return validator


# 校验抓包元数据使用的路径安全标识符
def validate_identifier(field_name: str, value: str) -> None:
    if not IDENTIFIER_PATTERN.match(value):
        raise ServiceError(
            422,
            "invalid_identifier",
            f"{field_name} 只能包含字母、数字、下划线、短横线和点且长度不超过 64: {value}",
        )


# 解析并校验 CapturePacket V1 元数据 JSON
def validate_capture_metadata(
    metadata_json: str, schema_path: Path | None = None
) -> dict:
    try:
        packet = json.loads(metadata_json)
    except json.JSONDecodeError as error:
        raise ServiceError(
            422, "invalid_metadata", f"metadata 必须是合法 JSON: {error.msg}"
        ) from error
    validator = get_schema_validator(schema_path)
    errors = sorted(validator.iter_errors(packet), key=lambda item: list(item.path))
    if errors:
        raise ServiceError(
            422,
            "invalid_metadata",
            f"CapturePacket V1 校验失败: {errors[0].message}",
        )
    for field_name in ("session_id", "scene_id", "camera_id", "batch_id"):
        validate_identifier(field_name, packet[field_name])
    validate_identifier("capture_id", packet["capture_id"])
    if packet.get("calibration_id") is not None:
        validate_identifier("calibration_id", packet["calibration_id"])
    return packet


# 将上传流式写入临时文件并校验 JPEG 内容与像素限制
async def save_upload_to_temp(
    upload_file: UploadFile, max_bytes: int, max_pixels: int
) -> ValidatedUpload:
    file_descriptor, raw_path = tempfile.mkstemp(prefix="crowdlens_upload_", suffix=".jpg")
    temp_path = Path(raw_path)
    os.close(file_descriptor)
    digest = hashlib.sha256()
    size_bytes = 0
    try:
        with temp_path.open("wb") as target_file:
            while True:
                chunk = await upload_file.read(READ_CHUNK_BYTES)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > max_bytes:
                    raise ServiceError(
                        413,
                        "image_too_large",
                        f"图片大小超过上限 {max_bytes} 字节",
                    )
                digest.update(chunk)
                target_file.write(chunk)
        if size_bytes == 0:
            raise ServiceError(422, "empty_image", "image 不能为空")
        width, height, image_format = inspect_jpeg_file(temp_path, max_pixels)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    return ValidatedUpload(
        temp_path=temp_path,
        size_bytes=size_bytes,
        sha256=digest.hexdigest(),
        width=width,
        height=height,
        format=image_format,
    )


# 校验临时文件是可解码 JPEG，并返回实际尺寸
def inspect_jpeg_file(temp_path: Path, max_pixels: int) -> tuple[int, int, str]:
    try:
        with Image.open(temp_path) as image_file:
            width, height = image_file.size
            if width <= 0 or height <= 0:
                raise ServiceError(422, "invalid_image", "图片尺寸非法")
            if width * height > max_pixels:
                raise ServiceError(
                    422,
                    "image_too_large",
                    f"图片像素数量超过上限 {max_pixels}",
                )
            image_file.verify()
        with Image.open(temp_path) as image_file:
            image_format = image_file.format
    except ServiceError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ServiceError(422, "invalid_image", "image 必须是可解码的 JPEG") from error
    if image_format != "JPEG":
        raise ServiceError(422, "invalid_image", "image 必须是 JPEG 格式")
    return width, height, "jpeg"


# 解析 CapturePacket V1 时间字段为 UTC datetime
def parse_packet_time(value: str, field_name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ServiceError(422, "invalid_timestamp", f"{field_name} 时间非法: {value}") from error
    if parsed.tzinfo is None:
        raise ServiceError(422, "invalid_timestamp", f"{field_name} 必须带时区")
    return parsed.astimezone(timezone.utc)
