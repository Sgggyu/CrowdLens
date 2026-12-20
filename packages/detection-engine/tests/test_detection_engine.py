"""独立 Detection Engine 真实模型推理测试。"""

from __future__ import annotations

import gc
import importlib.util
import json
import re
import threading
import weakref
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from crowdlens_detection import (
    DetectionContext,
    DetectionEngine,
    InferenceConfig,
    InvalidImageError,
)
from crowdlens_detection import engine as engine_module
from crowdlens_detection.models import create_inference_config_hash
from crowdlens_detection.visualization import draw_detection_boxes


def create_blank_image(width: int = 640, height: int = 480) -> np.ndarray:
    return np.full((height, width, 3), 255, dtype=np.uint8)


def test_engine_is_independent_of_backend_infrastructure():
    for module_name in ("fastapi", "sqlalchemy", "alembic", "minio", "redis", "paho"):
        assert importlib.util.find_spec(module_name) is None, module_name


def test_engine_detects_wildtrack_views(detection_engine, wildtrack_samples):
    assert isinstance(detection_engine, DetectionEngine)
    total_boxes = 0
    for view_key, (camera_id, image_path) in wildtrack_samples.items():
        result = detection_engine.detect(
            image_path,
            DetectionContext(
                capture_id=f"test-{view_key}",
                camera_id=camera_id,
            ),
        )
        assert result.capture_id == f"test-{view_key}"
        assert result.camera_id == camera_id
        assert result.image_size.width == 1920
        assert result.image_size.height == 1080
        assert result.person_count == len(result.boxes)
        total_boxes += result.person_count

        for box in result.boxes:
            assert 0.0 <= box.x1 < box.x2 <= 1920.0
            assert 0.0 <= box.y1 < box.y2 <= 1080.0
            assert 0.0 < box.confidence <= 1.0
        assert re.fullmatch(r"[0-9a-f]{64}", result.config_hash)
        assert result.config_hash == create_inference_config_hash(
            detection_engine.config
        )
        assert result.inference_ms > 0
        assert result.model_version.startswith("yolov8n.pt:sha256:")
        assert result.model_version.endswith(
            engine_module.get_weight_file_sha256(detection_engine.weights_path)
        )
        assert result.inference_config == detection_engine.config.to_dict()
    assert total_boxes > 0



def test_zero_person_image_returns_empty_result(detection_engine):
    result = detection_engine.detect(
        create_blank_image(),
        DetectionContext(capture_id="zero", camera_id="CAM_002"),
    )
    assert result.person_count == 0
    assert result.boxes == []
    assert result.image_size.width == 640
    assert result.image_size.height == 480
    assert result.to_dict()["boxes"] == []


def test_invalid_image_produces_clear_error(detection_engine, tmp_path: Path):
    with pytest.raises(InvalidImageError, match="图像文件不存在"):
        detection_engine.detect(tmp_path / "missing.png")

    corrupt_path = tmp_path / "corrupt.jpg"
    corrupt_path.write_bytes(b"broken")
    with pytest.raises(InvalidImageError, match="无法解码图像文件"):
        detection_engine.detect(corrupt_path)

    with pytest.raises(InvalidImageError, match="H×W×3"):
        detection_engine.detect(np.zeros((10, 10), dtype=np.uint8))


def test_repeated_detection_initializes_model_once(
    weights_path, monkeypatch, wildtrack_samples
):
    call_count = {"count": 0}
    original_loader = engine_module.load_yolo_model

    # 包装真实模型加载函数统计调用次数
    def counting_loader(weights_file_path: Path):
        call_count["count"] += 1
        return original_loader(weights_file_path)

    monkeypatch.setattr(engine_module, "load_yolo_model", counting_loader)
    engine = DetectionEngine(model_path=weights_path)
    assert call_count["count"] == 1

    first_path = next(iter(wildtrack_samples.values()))[1]
    first_result = engine.detect(first_path)
    second_result = engine.detect(first_path)
    assert call_count["count"] == 1
    assert first_result.person_count == second_result.person_count


def test_batch_detection_streams_and_releases_input_images(detection_engine):
    image_references: list[weakref.ReferenceType] = []

    # 生成器逐张产生图片数组并记录弱引用
    def create_items():
        for index in range(3):
            image_array = create_blank_image(320, 240)
            image_references.append(weakref.ref(image_array))
            yield image_array, DetectionContext(
                capture_id=f"batch-{index}",
                camera_id="CAM_002",
            )

    iterator = detection_engine.detect_batch(create_items())
    processed_results = []
    for result in iterator:
        processed_results.append(result)
        gc.collect()
        if len(processed_results) == 2:
            assert image_references[0]() is None

    assert len(processed_results) == 3
    assert [result.capture_id for result in processed_results] == [
        "batch-0",
        "batch-1",
        "batch-2",
    ]
    assert all(result.person_count == 0 for result in processed_results)


def test_concurrent_inference_is_serialized_and_safe(detection_engine):
    barrier = threading.Barrier(2)

    # 并发调用同一 Engine，预期互斥锁保护模型内部状态
    def run_detection():
        barrier.wait(timeout=10)
        return detection_engine.detect(
            create_blank_image(320, 240),
            DetectionContext(capture_id="thread", camera_id="CAM_002"),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(run_detection) for _ in range(2)]
        results = [future.result(timeout=60) for future in futures]
    assert [result.capture_id for result in results] == ["thread", "thread"]
    assert all(result.person_count == len(result.boxes) for result in results)


def test_engine_output_maps_losslessly_to_database_json(
    detection_engine, wildtrack_samples
):
    camera_id, image_path = wildtrack_samples["C2"]
    result = detection_engine.detect(
        image_path,
        DetectionContext(capture_id="mapping-test", camera_id=camera_id),
    )
    payload = result.to_dict()
    database_payload = {
        "detection_id": "650e8400-e29b-41d4-a716-446655440000",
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
    assert restored == database_payload
    assert restored["person_count"] == len(restored["boxes"])
    assert all(
        set(box) == {"x1", "y1", "x2", "y2", "confidence"}
        for box in restored["boxes"]
    )
    assert len(restored["config_hash"]) == 64
    assert restored["model_version"].startswith("yolov8n.pt:sha256:")


def test_visualization_draws_boxes_without_modifying_original(
    detection_engine, wildtrack_samples
):
    camera_id, image_path = wildtrack_samples["C2"]
    from crowdlens_detection.image_input import load_image_array

    image_array = load_image_array(image_path)
    original_hash = hash(image_array.tobytes())
    result = detection_engine.detect(
        image_array, DetectionContext(camera_id=camera_id)
    )
    visualized = draw_detection_boxes(image_array, result)

    assert visualized.shape == image_array.shape
    assert hash(image_array.tobytes()) == original_hash
    if result.person_count > 0:
        assert not np.array_equal(visualized, image_array)
