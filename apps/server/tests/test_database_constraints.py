"""数据库关系、约束与删除策略测试。"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from support import (
    SAMPLE_BOXES,
    create_batch,
    create_calibration,
    create_camera,
    create_detection_result,
    create_photo,
    create_scene,
    create_session,
    seed_base_records,
)

from crowdlens_server.database.models import (
    Camera,
    CameraCalibration,
    CaptureBatch,
    CaptureSession,
    DetectionResult,
    Photo,
    Scene,
)


# 断言在独立事务提交时触发数据库完整性错误
def expect_integrity_error(session_factory, operation) -> None:
    with pytest.raises(IntegrityError):
        with session_factory() as session:
            operation(session)
            session.commit()


def test_scene_camera_one_to_many_and_foreign_key(session_factory):
    with session_factory() as session:
        create_scene(session, "SCENE_A")
        create_camera(session, "CAM_002", scene_id="SCENE_A")
        create_camera(session, "CAM_005", scene_id="SCENE_A", name="Camera 5")
        session.commit()

    with session_factory() as session:
        camera_count = session.scalar(
            select(func.count()).select_from(Camera).where(Camera.scene_id == "SCENE_A")
        )
        assert camera_count == 2

    expect_integrity_error(
        session_factory,
        lambda session: create_camera(session, "CAM_BAD", scene_id="SCENE_MISSING"),
    )
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(session.get(Scene, "SCENE_A")),
    )


def test_camera_calibration_versions_and_single_active(session_factory):
    with session_factory() as session:
        create_scene(session)
        create_camera(session)
        create_calibration(
            session,
            "CAL_CAM_002_V1",
            camera_id="CAM_002",
            version=1,
            is_active=True,
        )
        create_calibration(
            session,
            "CAL_CAM_002_V2",
            camera_id="CAM_002",
            version=2,
            is_active=False,
        )
        session.commit()

    with session_factory() as session:
        version_count = session.scalar(
            select(func.count())
            .select_from(CameraCalibration)
            .where(CameraCalibration.camera_id == "CAM_002")
        )
        assert version_count == 2

    expect_integrity_error(
        session_factory,
        lambda session: create_calibration(
            session,
            "CAL_CAM_002_DUP_VERSION",
            camera_id="CAM_002",
            version=1,
            is_active=False,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_calibration(
            session,
            "CAL_CAM_002_OTHER_ACTIVE",
            camera_id="CAM_002",
            version=3,
            is_active=True,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_calibration(
            session,
            "CAL_BAD_CAMERA",
            camera_id="CAM_MISSING",
            version=1,
            is_active=True,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(session.get(Camera, "CAM_002")),
    )


def test_referenced_calibration_cannot_be_overwritten_or_deleted(session_factory):
    with session_factory() as session:
        seed_base_records(session)
        create_calibration(
            session,
            "CAL_CAM_002_V1",
            camera_id="CAM_002",
            version=1,
            is_active=True,
        )
        session.flush()
        create_photo(session, calibration_id="CAL_CAM_002_V1")
        session.commit()

    def update_referenced_calibration(session):
        calibration = session.get(CameraCalibration, "CAL_CAM_002_V1")
        calibration.intrinsic_matrix = [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]

    expect_integrity_error(session_factory, update_referenced_calibration)
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(
            session.get(CameraCalibration, "CAL_CAM_002_V1")
        ),
    )

    with session_factory() as session:
        calibration = session.get(CameraCalibration, "CAL_CAM_002_V1")
        calibration.is_active = False
        session.commit()
        assert calibration.is_active is False


def test_sessions_can_reuse_batch_id_and_batch_constraints(session_factory):
    with session_factory() as session:
        create_scene(session)
        create_camera(session)
        create_session(session, "SESSION_A")
        create_session(session, "SESSION_B")
        create_batch(session, "SESSION_A", "BATCH_00000000", sequence=0)
        create_batch(session, "SESSION_B", "BATCH_00000000", sequence=0)
        create_batch(
            session,
            "SESSION_A",
            "BATCH_000005",
            sequence=5,
            expected_camera_ids=["CAM_002"],
        )
        session.commit()

    with session_factory() as session:
        batch_count = session.scalar(
            select(func.count())
            .select_from(CaptureBatch)
            .where(CaptureBatch.batch_id == "BATCH_00000000")
        )
        assert batch_count == 2

    expect_integrity_error(
        session_factory,
        lambda session: create_batch(
            session, "SESSION_A", "BATCH_00000000", sequence=1
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_batch(
            session, "SESSION_MISSING", "BATCH_00000001", sequence=0
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_batch(
            session, "SESSION_A", "BATCH_NEGATIVE", sequence=-1
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(session.get(CaptureSession, "SESSION_A")),
    )


def test_session_expected_camera_validation(session_factory):
    def create_empty_session(session):
        create_scene(session)
        create_session(session, "SESSION_EMPTY", expected_camera_ids=[])

    expect_integrity_error(session_factory, create_empty_session)


def test_photo_relationship_and_uniqueness_constraints(session_factory):
    with session_factory() as session:
        create_scene(session, "SCENE_A")
        create_scene(session, "SCENE_B")
        create_camera(session, "CAM_002", scene_id="SCENE_A")
        create_camera(session, "CAM_005", scene_id="SCENE_A", name="Camera 5")
        create_camera(session, "CAM_009", scene_id="SCENE_B", name="Camera 9")
        create_calibration(
            session,
            "CAL_CAM_002_V1",
            camera_id="CAM_002",
            version=1,
            is_active=True,
        )
        create_calibration(
            session,
            "CAL_CAM_005_V1",
            camera_id="CAM_005",
            version=1,
            is_active=True,
        )
        create_calibration(
            session,
            "CAL_CAM_009_V1",
            camera_id="CAM_009",
            version=1,
            is_active=True,
        )
        create_session(
            session,
            "SESSION_A",
            scene_id="SCENE_A",
            expected_camera_ids=["CAM_002", "CAM_005"],
        )
        create_batch(session, "SESSION_A", "BATCH_00000000", sequence=0)
        create_batch(session, "SESSION_A", "BATCH_00000001", sequence=1)
        create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440001",
            "SESSION_A",
            "BATCH_00000000",
            "CAM_002",
            "CAL_CAM_002_V1",
            object_key="raw/p1.jpg",
        )
        create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440002",
            "SESSION_A",
            "BATCH_00000000",
            "CAM_005",
            calibration_id=None,
            object_key="raw/p2.jpg",
        )
        session.commit()

    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440003",
            "SESSION_A",
            "BATCH_00000000",
            "CAM_002",
            calibration_id=None,
            object_key="raw/p3.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440004",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_005",
            calibration_id="CAL_CAM_002_V1",
            object_key="raw/p4.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440005",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_002",
            calibration_id="CAL_MISSING",
            object_key="raw/p5.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440006",
            "SESSION_MISSING",
            "BATCH_00000000",
            "CAM_002",
            calibration_id=None,
            object_key="raw/p6.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440007",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_MISSING",
            calibration_id=None,
            object_key="raw/p7.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440008",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_002",
            calibration_id=None,
            object_key="raw/p1.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440009",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_002",
            calibration_id=None,
            object_key="raw/p9.jpg",
            sha256="A" * 64,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_photo(
            session,
            "550e8400-e29b-41d4-a716-446655440010",
            "SESSION_A",
            "BATCH_00000001",
            "CAM_009",
            calibration_id="CAL_CAM_009_V1",
            object_key="raw/p10.jpg",
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(
            session.get(CaptureBatch, ("SESSION_A", "BATCH_00000000"))
        ),
    )


def test_detection_result_constraints_and_multiple_configs(session_factory):
    with session_factory() as session:
        seed_base_records(session)
        create_photo(session, "550e8400-e29b-41d4-a716-446655440030")
        session.flush()
        create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440001",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="c" * 64,
        )
        create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440002",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="d" * 64,
        )
        create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440003",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8s",
            config_hash="c" * 64,
            boxes=[],
            person_count=0,
        )
        session.commit()

    with session_factory() as session:
        result_count = session.scalar(
            select(func.count()).select_from(DetectionResult)
        )
        assert result_count == 3

    expect_integrity_error(
        session_factory,
        lambda session: create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440004",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="c" * 64,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440005",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="e" * 64,
            boxes=SAMPLE_BOXES,
            person_count=2,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440006",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="f" * 64,
            boxes={"invalid": "object"},
            person_count=0,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440007",
            "550e8400-e29b-41d4-a716-446655440030",
            model_version="yolov8n",
            config_hash="1" * 64,
            boxes=[],
            person_count=0,
            inference_config=["not", "object"],
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: create_detection_result(
            session,
            "650e8400-e29b-41d4-a716-446655440008",
            "CAPTURE_MISSING",
            model_version="yolov8n",
            config_hash="2" * 64,
        ),
    )
    expect_integrity_error(
        session_factory,
        lambda session: session.delete(
            session.get(Photo, "550e8400-e29b-41d4-a716-446655440030")
        ),
    )
