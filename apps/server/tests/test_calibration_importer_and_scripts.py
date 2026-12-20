"""WILDTRACK 标定导入与数据初始化脚本测试。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import select

from support import (
    SERVER_ROOT,
    create_calibration,
    create_camera,
    create_scene,
    upgrade_database,
)

from crowdlens_server.config import PROJECT_ROOT
from crowdlens_server.database.base import (
    create_database_engine,
    create_database_session_factory,
)
from crowdlens_server.database.models import (
    Camera,
    CameraCalibration,
    CaptureBatch,
    CaptureSession,
    Scene,
)

SCRIPTS_ROOT = SERVER_ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

import import_wildtrack_calibrations as calibration_importer  # noqa: E402

CALIBRATION_DIR = (
    PROJECT_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "calibrations"
)
requires_wildtrack_calibrations = pytest.mark.skipif(
    not CALIBRATION_DIR.is_dir(),
    reason="本地缺少 WILDTRACK 标定文件，需先从官方归档解压 calibrations 目录",
)
EXPECTED_INTRINSIC_K_VALUES = {
    "CAL_CAM_002_V1": 1707.266845703125,
    "CAL_CAM_005_V1": 1708.6573486328125,
    "CAL_CAM_006_V1": 1742.977783203125,
}
EXPECTED_TRANSLATION_VALUES = {
    "CAL_CAM_002_V1": [1195.231201171875, -336.5144958496094, 2040.53955078125],
    "CAL_CAM_005_V1": [836.6625366210938, 85.86837005615234, 600.2880859375],
    "CAL_CAM_006_V1": [-338.5532531738281, 62.87659454345703, 1044.094482421875],
}
EXPECTED_CAMERA_VALUES = {
    "CAL_CAM_002_V1": "CAM_002",
    "CAL_CAM_005_V1": "CAM_005",
    "CAL_CAM_006_V1": "CAM_006",
}


# 为导入测试初始化场景与三个逻辑相机
def seed_scene_and_cameras(session_factory, with_cameras: bool = True) -> None:
    with session_factory() as session:
        create_scene(session)
        if with_cameras:
            create_camera(session, "CAM_002", name="Camera 2 · c2")
            create_camera(session, "CAM_005", name="Camera 5 · c5")
            create_camera(session, "CAM_006", name="Camera 6 · c6")
        session.commit()


@requires_wildtrack_calibrations
def test_imports_real_wildtrack_calibrations_and_is_idempotent(session_factory):
    seed_scene_and_cameras(session_factory)
    summary = calibration_importer.import_wildtrack_calibrations(
        CALIBRATION_DIR, session_factory
    )
    assert sorted(summary["inserted"]) == [
        "CAL_CAM_002_V1",
        "CAL_CAM_005_V1",
        "CAL_CAM_006_V1",
    ]
    assert summary["skipped"] == []

    second_summary = calibration_importer.import_wildtrack_calibrations(
        CALIBRATION_DIR, session_factory
    )
    assert second_summary["inserted"] == []
    assert sorted(second_summary["skipped"]) == [
        "CAL_CAM_002_V1",
        "CAL_CAM_005_V1",
        "CAL_CAM_006_V1",
    ]

    with session_factory() as session:
        calibrations = {
            row.calibration_id: row
            for row in session.scalars(select(CameraCalibration)).all()
        }
    assert set(calibrations) == set(EXPECTED_INTRINSIC_K_VALUES)

    for calibration_id, calibration in calibrations.items():
        assert calibration.camera_id == EXPECTED_CAMERA_VALUES[calibration_id]
        assert calibration.version == 1
        assert calibration.image_width == 1920
        assert calibration.image_height == 1080
        assert calibration.coordinate_unit == "cm"
        assert calibration.source == "WILDTRACK"
        assert calibration.homography_matrix is None
        assert calibration.is_active is True
        assert calibration.distortion_coeffs == [0.0, 0.0, 0.0, 0.0, 0.0]
        assert calibration.intrinsic_matrix[0][0] == pytest.approx(
            EXPECTED_INTRINSIC_K_VALUES[calibration_id]
        )
        assert calibration.translation_vector == pytest.approx(
            EXPECTED_TRANSLATION_VALUES[calibration_id]
        )
        rotation = np.array(calibration.rotation_matrix)
        assert rotation.shape == (3, 3)
        assert np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
        assert np.isclose(np.linalg.det(rotation), 1.0, atol=1e-5)
        assert "intrinsic_zero" in calibration.source_file
        assert "extrinsic" in calibration.source_file
        assert "-3,-9" in calibration.world_coordinate_note
        assert "PNG" in calibration.preprocessing_note
        assert "JPEG" in calibration.preprocessing_note

    source_file_map = {
        "CAL_CAM_002_V1": ("intr_CVLab2.xml", "extr_CVLab2.xml"),
        "CAL_CAM_005_V1": ("intr_IDIAP1.xml", "extr_IDIAP1.xml"),
        "CAL_CAM_006_V1": ("intr_IDIAP2.xml", "extr_IDIAP2.xml"),
    }
    for calibration_id, file_names in source_file_map.items():
        source_file = calibrations[calibration_id].source_file
        assert file_names[0] in source_file
        assert file_names[1] in source_file


@requires_wildtrack_calibrations
def test_conflicting_calibration_is_not_overwritten(session_factory):
    seed_scene_and_cameras(session_factory)
    calibration_importer.import_wildtrack_calibrations(CALIBRATION_DIR, session_factory)

    sentinel_matrix = [
        [9.0, 0.0, 0.0],
        [0.0, 9.0, 0.0],
        [0.0, 0.0, 1.0],
    ]
    with session_factory() as session:
        calibration = session.get(CameraCalibration, "CAL_CAM_002_V1")
        calibration.intrinsic_matrix = sentinel_matrix
        session.commit()

    with pytest.raises(RuntimeError, match="拒绝覆盖历史版本"):
        calibration_importer.import_wildtrack_calibrations(
            CALIBRATION_DIR, session_factory
        )

    with session_factory() as session:
        calibration = session.get(CameraCalibration, "CAL_CAM_002_V1")
        assert calibration.intrinsic_matrix == sentinel_matrix
        assert session.scalar(select(CameraCalibration).where(
            CameraCalibration.calibration_id == "CAL_CAM_005_V1"
        )) is not None


def test_same_camera_version_occupied_rejected(session_factory):
    seed_scene_and_cameras(session_factory)
    with session_factory() as session:
        create_calibration(
            session,
            "CAL_CAM_002_ALT",
            camera_id="CAM_002",
            version=1,
            is_active=False,
        )
        session.commit()

    with pytest.raises(RuntimeError, match="占用"):
        calibration_importer.import_wildtrack_calibrations(
            CALIBRATION_DIR, session_factory
        )

    with session_factory() as session:
        assert session.scalar(select(CameraCalibration).where(
            CameraCalibration.calibration_id == "CAL_CAM_002_V1"
        )) is None


def test_other_active_calibration_rejected(session_factory):
    seed_scene_and_cameras(session_factory)
    with session_factory() as session:
        create_calibration(
            session,
            "CAL_CAM_002_V2",
            camera_id="CAM_002",
            version=2,
            is_active=True,
        )
        session.commit()

    with pytest.raises(RuntimeError, match="其他有效标定版本"):
        calibration_importer.import_wildtrack_calibrations(
            CALIBRATION_DIR, session_factory
        )

    with session_factory() as session:
        assert session.scalar(select(CameraCalibration).where(
            CameraCalibration.calibration_id == "CAL_CAM_002_V1"
        )) is None


@requires_wildtrack_calibrations
def test_missing_camera_and_missing_directory_are_reported(session_factory, tmp_path):
    seed_scene_and_cameras(session_factory, with_cameras=False)
    with pytest.raises(RuntimeError, match="缺少逻辑相机"):
        calibration_importer.import_wildtrack_calibrations(
            CALIBRATION_DIR, session_factory
        )

    with session_factory() as session:
        assert session.scalar(select(CameraCalibration)) is None

    with pytest.raises(FileNotFoundError, match="标定目录不存在"):
        calibration_importer.import_wildtrack_calibrations(
            tmp_path / "missing-calibrations", session_factory
        )


@requires_wildtrack_calibrations
def test_seed_and_import_cli_scripts(database_url):
    upgrade_database(database_url)
    environment = os.environ.copy()
    environment["CROWDLENS_DATABASE_URL"] = database_url

    seed_command = [sys.executable, str(SERVER_ROOT / "scripts" / "init_test_data.py")]
    first_seed = subprocess.run(
        seed_command, cwd=SERVER_ROOT, env=environment, capture_output=True, text=True
    )
    assert first_seed.returncode == 0, first_seed.stderr
    assert "新增 scene=1 camera=3 session=1 batch=1" in first_seed.stdout
    second_seed = subprocess.run(
        seed_command, cwd=SERVER_ROOT, env=environment, capture_output=True, text=True
    )
    assert second_seed.returncode == 0, second_seed.stderr
    assert "新增 scene=0 camera=0 session=0 batch=0" in second_seed.stdout

    import_command = [
        sys.executable,
        str(SERVER_ROOT / "scripts" / "import_wildtrack_calibrations.py"),
    ]
    first_import = subprocess.run(
        import_command, cwd=SERVER_ROOT, env=environment, capture_output=True, text=True
    )
    assert first_import.returncode == 0, first_import.stderr
    assert "新增 3，跳过已存在 0" in first_import.stdout
    second_import = subprocess.run(
        import_command, cwd=SERVER_ROOT, env=environment, capture_output=True, text=True
    )
    assert second_import.returncode == 0, second_import.stderr
    assert "新增 0，跳过已存在 3" in second_import.stdout

    engine = create_database_engine(database_url)
    try:
        session_factory = create_database_session_factory(engine)
        with session_factory() as session:
            scene = session.get(Scene, "SCENE_ETH")
            assert scene.world_origin_x_m == -3.0
            assert scene.world_origin_y_m == -9.0
            assert scene.width_m == 12.0
            assert scene.height_m == 36.0
            assert scene.alarm_threshold == 30

            cameras = session.scalars(select(Camera).order_by(Camera.camera_id)).all()
            assert [camera.camera_id for camera in cameras] == [
                "CAM_002",
                "CAM_005",
                "CAM_006",
            ]

            capture_session = session.get(CaptureSession, "SESSION_WILDTRACK")
            assert capture_session.expected_camera_ids == [
                "CAM_002",
                "CAM_005",
                "CAM_006",
            ]
            assert capture_session.source == "simulation"
            assert capture_session.status == "active"
            assert capture_session.created_at.tzinfo is not None

            batch = session.get(CaptureBatch, ("SESSION_WILDTRACK", "BATCH_00000000"))
            assert batch.sequence == 0
            assert batch.expected_camera_ids is None
            assert batch.status == "pending"

            calibrations = session.scalars(select(CameraCalibration)).all()
            assert len(calibrations) == 3
            assert sum(1 for item in calibrations if item.is_active) == 3
    finally:
        engine.dispose()
