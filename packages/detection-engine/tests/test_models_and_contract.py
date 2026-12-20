"""检测数据模型与数据库字段映射测试。"""

from __future__ import annotations

import json
import re

import pytest

from crowdlens_detection.models import (
    DetectionBox,
    DetectionContext,
    DetectionResult,
    ImageSize,
    InferenceConfig,
    create_inference_config_hash,
)


# 构造无模型依赖的测试检测结果
def create_sample_result(boxes: list[DetectionBox] | None = None) -> DetectionResult:
    config = InferenceConfig()
    result_boxes = boxes if boxes is not None else [
        DetectionBox(10.0, 20.0, 30.0, 80.0, 0.9)
    ]
    return DetectionResult(
        capture_id="550e8400-e29b-41d4-a716-446655440000",
        camera_id="CAM_002",
        image_size=ImageSize(width=1920, height=1080),
        boxes=result_boxes,
        person_count=len(result_boxes),
        model_version="yolov8n.pt:sha256:" + "a" * 64,
        inference_config=config.to_dict(),
        config_hash=create_inference_config_hash(config),
        inference_ms=12.5,
    )


def test_inference_config_validates_and_hashes_deterministically():
    config = InferenceConfig(confidence=0.40, iou=0.45, imgsz=640, max_det=300)
    payload = config.to_dict()

    assert payload == {
        "confidence": 0.40,
        "iou": 0.45,
        "imgsz": 640,
        "max_det": 300,
        "classes": [0],
        "agnostic_nms": False,
        "device": "cpu",
    }
    config_hash = create_inference_config_hash(config)
    assert re.fullmatch(r"[0-9a-f]{64}", config_hash)
    assert config_hash == create_inference_config_hash(
        InferenceConfig(confidence=0.40, iou=0.45, imgsz=640, max_det=300)
    )
    assert config_hash != create_inference_config_hash(
        InferenceConfig(confidence=0.25, iou=0.45, imgsz=640, max_det=300)
    )

    with pytest.raises(ValueError, match="confidence"):
        InferenceConfig(confidence=1.5)
    with pytest.raises(ValueError, match="iou"):
        InferenceConfig(iou=-0.1)
    with pytest.raises(ValueError, match="imgsz"):
        InferenceConfig(imgsz=0)
    with pytest.raises(ValueError, match="max_det"):
        InferenceConfig(max_det=0)


def test_detection_context_defaults_to_none():
    context = DetectionContext()
    assert context.capture_id is None
    assert context.camera_id is None


def test_detection_result_rejects_person_count_mismatch():
    with pytest.raises(ValueError, match="person_count"):
        DetectionResult(
            capture_id=None,
            camera_id=None,
            image_size=ImageSize(10, 10),
            boxes=[],
            person_count=1,
            model_version="model",
            inference_config={},
            config_hash="0" * 64,
            inference_ms=1.0,
        )

    with pytest.raises(ValueError, match="inference_ms"):
        DetectionResult(
            capture_id=None,
            camera_id=None,
            image_size=ImageSize(10, 10),
            boxes=[],
            person_count=0,
            model_version="model",
            inference_config={},
            config_hash="0" * 64,
            inference_ms=-1.0,
        )


def test_detection_result_to_dict_is_json_lossless_mapping():
    result = create_sample_result()
    payload = result.to_dict()

    assert set(payload) == {
        "capture_id",
        "camera_id",
        "image_size",
        "boxes",
        "person_count",
        "model_version",
        "inference_config",
        "config_hash",
        "inference_ms",
    }
    assert payload["image_size"] == {"width": 1920, "height": 1080}
    assert payload["boxes"] == [
        {"x1": 10.0, "y1": 20.0, "x2": 30.0, "y2": 80.0, "confidence": 0.9}
    ]
    assert payload["person_count"] == 1

    round_tripped = json.loads(json.dumps(payload, ensure_ascii=False))
    assert round_tripped == payload

    # 映射到 detection_result 表字段时保持无损且可直接 JSON 序列化
    database_payload = {
        "capture_id": payload["capture_id"],
        "model_version": payload["model_version"],
        "config_hash": payload["config_hash"],
        "inference_config": payload["inference_config"],
        "boxes": payload["boxes"],
        "person_count": payload["person_count"],
        "inference_ms": payload["inference_ms"],
    }
    serialized = json.dumps(database_payload, ensure_ascii=False)
    restored = json.loads(serialized)
    assert restored["boxes"] == payload["boxes"]
    assert restored["person_count"] == len(restored["boxes"])
    assert restored["inference_config"] == payload["inference_config"]


def test_zero_person_result_is_valid_mapping():
    result = create_sample_result(boxes=[])
    payload = result.to_dict()
    assert payload["person_count"] == 0
    assert payload["boxes"] == []
    assert json.loads(json.dumps(payload))["boxes"] == []
