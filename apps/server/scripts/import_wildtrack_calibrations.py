"""导入 WILDTRACK C2/C5/C6 真实标定参数到数据库。"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from xml.etree import ElementTree

import cv2
import numpy as np
from sqlalchemy import select

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from crowdlens_server.config import (  # noqa: E402
    DEFAULT_WILDTRACK_CALIBRATION_DIR,
    get_database_url,
)
from crowdlens_server.database.base import (  # noqa: E402
    create_database_engine,
    create_database_session_factory,
)
from crowdlens_server.database.models import (  # noqa: E402
    Camera,
    CameraCalibration,
)

WILDTRACK_IMAGE_WIDTH = 1920
WILDTRACK_IMAGE_HEIGHT = 1080
WILDTRACK_CALIBRATION_SPECS = (
    {
        "view": "c2",
        "camera_id": "CAM_002",
        "calibration_id": "CAL_CAM_002_V1",
        "version": 1,
        "intrinsic_file": "intrinsic_zero/intr_CVLab2.xml",
        "extrinsic_file": "extrinsic/extr_CVLab2.xml",
    },
    {
        "view": "c5",
        "camera_id": "CAM_005",
        "calibration_id": "CAL_CAM_005_V1",
        "version": 1,
        "intrinsic_file": "intrinsic_zero/intr_IDIAP1.xml",
        "extrinsic_file": "extrinsic/extr_IDIAP1.xml",
    },
    {
        "view": "c6",
        "camera_id": "CAM_006",
        "calibration_id": "CAL_CAM_006_V1",
        "version": 1,
        "intrinsic_file": "intrinsic_zero/intr_IDIAP2.xml",
        "extrinsic_file": "extrinsic/extr_IDIAP2.xml",
    },
)
COORDINATE_UNIT = "cm"
WORLD_COORDINATE_NOTE = (
    "WILDTRACK 原生世界坐标：地面 Z=0，X/Y 与标注网格一致，平移向量单位为 cm；"
    "与 CrowdLens 米制坐标转换：X_m=X_cm/100、Y_m=Y_cm/100、Z_m=Z_cm/100；"
    "SCENE_ETH 世界原点 (-3,-9) m，范围 12m×36m"
)
DISTORTION_NOTE = (
    "使用 calibrations/intrinsic_zero；WILDTRACK 提供图像已去畸变，畸变系数全为 0"
)
PREPROCESSING_NOTE = (
    "WILDTRACK 源帧为 1920×1080 PNG；Simulator 仅 convert(RGB) 后以 quality=90 "
    "转存 JPEG，无旋转、裁剪或缩放，标定像素坐标可直接对应输出 JPEG"
)


# 从 OpenCV XML 读取矩阵维度和有限数值
def load_xml_matrix(xml_path: Path, element_name: str) -> tuple[int, int, list[float]]:
    root = ElementTree.parse(xml_path).getroot()
    element = root.find(element_name)
    if element is None:
        raise ValueError(f"标定文件缺少元素 {element_name}: {xml_path}")
    rows = int(element.findtext("rows") or 0)
    cols = int(element.findtext("cols") or 0)
    data_text = element.findtext("data")
    if rows <= 0 or cols <= 0 or not data_text:
        raise ValueError(f"标定矩阵维度或数据为空 {element_name}: {xml_path}")
    values = [float(item) for item in data_text.split()]
    if len(values) != rows * cols:
        raise ValueError(
            f"标定矩阵元素数量不匹配 {element_name}: {len(values)} != {rows}×{cols}"
        )
    if not all(math.isfinite(item) for item in values):
        raise ValueError(f"标定矩阵包含非有限数值 {element_name}: {xml_path}")
    return rows, cols, values


# 从外参 XML 读取三元素向量
def load_xml_vector(xml_path: Path, element_name: str) -> list[float]:
    root = ElementTree.parse(xml_path).getroot()
    element = root.find(element_name)
    if element is None or not element.text:
        raise ValueError(f"外参文件缺少元素 {element_name}: {xml_path}")
    values = [float(item) for item in element.text.split()]
    if len(values) != 3 or not all(math.isfinite(item) for item in values):
        raise ValueError(f"外参向量必须为 3 个有限数值 {element_name}: {xml_path}")
    return values


# 构建单台相机的标定记录并完成矩阵合法性校验
def build_calibration_record(
    calibration_dir: Path, spec: dict[str, str | int]
) -> dict[str, object]:
    intrinsic_path = calibration_dir / str(spec["intrinsic_file"])
    extrinsic_path = calibration_dir / str(spec["extrinsic_file"])
    if not intrinsic_path.is_file():
        raise FileNotFoundError(f"缺少标定文件: {intrinsic_path}")
    if not extrinsic_path.is_file():
        raise FileNotFoundError(f"缺少标定文件: {extrinsic_path}")

    # 解析内参矩阵与零畸变系数
    k_rows, k_cols, k_values = load_xml_matrix(intrinsic_path, "camera_matrix")
    if (k_rows, k_cols) != (3, 3):
        raise ValueError(f"内参矩阵必须为 3×3: {intrinsic_path}")
    d_rows, d_cols, d_values = load_xml_matrix(
        intrinsic_path, "distortion_coefficients"
    )
    if d_rows * d_cols <= 0:
        raise ValueError(f"畸变系数不能为空: {intrinsic_path}")
    if not all(math.isclose(item, 0.0, abs_tol=1e-12) for item in d_values):
        raise ValueError(
            f"intrinsic_zero 应包含全零畸变系数，实际非零: {intrinsic_path}"
        )

    # 解析外参旋转向量与平移向量并用 Rodrigues 转换旋转矩阵
    rotation_vector = load_xml_vector(extrinsic_path, "rvec")
    translation_vector = load_xml_vector(extrinsic_path, "tvec")
    rotation_matrix, _ = cv2.Rodrigues(np.array(rotation_vector, dtype=np.float64))
    rotation_values = rotation_matrix.astype(float).tolist()
    if not np.allclose(np.array(rotation_values).T @ np.array(rotation_values), np.eye(3), atol=1e-5):
        raise ValueError(f"旋转矩阵不满足正交性: {extrinsic_path}")
    if not math.isclose(float(np.linalg.det(rotation_matrix)), 1.0, abs_tol=1e-5):
        raise ValueError(f"旋转矩阵行列式不为 1: {extrinsic_path}")

    intrinsic_values = [
        [float(k_values[row * 3 + col]) for col in range(3)] for row in range(3)
    ]
    source_file = (
        f"calibrations/{spec['intrinsic_file']}; calibrations/{spec['extrinsic_file']}"
    )
    return {
        "calibration_id": str(spec["calibration_id"]),
        "camera_id": str(spec["camera_id"]),
        "version": int(spec["version"]),
        "image_width": WILDTRACK_IMAGE_WIDTH,
        "image_height": WILDTRACK_IMAGE_HEIGHT,
        "intrinsic_matrix": intrinsic_values,
        "distortion_coeffs": [float(item) for item in d_values],
        "rotation_matrix": rotation_values,
        "translation_vector": translation_vector,
        "homography_matrix": None,
        "source": "WILDTRACK",
        "source_file": source_file,
        "coordinate_unit": COORDINATE_UNIT,
        "world_coordinate_note": WORLD_COORDINATE_NOTE,
        "distortion_note": DISTORTION_NOTE,
        "preprocessing_note": PREPROCESSING_NOTE,
        "is_active": True,
    }


# 比较标定字段值是否一致，用于重复导入的幂等判断
def values_are_equal(expected, actual) -> bool:
    if isinstance(expected, float) or isinstance(actual, float):
        if not isinstance(expected, (int, float)) or not isinstance(actual, (int, float)):
            return False
        return math.isclose(float(expected), float(actual), rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return False
        return all(values_are_equal(left, right) for left, right in zip(expected, actual))
    return expected == actual


# 判断数据库中已有标定记录是否与待导入记录一致
def calibration_records_match(existing: CameraCalibration, record: dict[str, object]) -> bool:
    for field_name, expected_value in record.items():
        if not values_are_equal(expected_value, getattr(existing, field_name)):
            return False
    return True


# 导入全部 WILDTRACK 标定记录，拒绝覆盖冲突或已有其他有效版本
def import_wildtrack_calibrations(
    calibration_dir: Path, session_factory
) -> dict[str, list[str]]:
    if not calibration_dir.is_dir():
        raise FileNotFoundError(f"标定目录不存在: {calibration_dir}")

    # 先校验全部源文件，避免数据库写入中途失败
    records = [
        build_calibration_record(calibration_dir, spec)
        for spec in WILDTRACK_CALIBRATION_SPECS
    ]

    inserted: list[str] = []
    skipped: list[str] = []
    with session_factory() as session:
        # 确认逻辑相机已存在，标定必须归属已配置相机
        missing_camera_ids = [
            str(record["camera_id"])
            for record in records
            if session.get(Camera, str(record["camera_id"])) is None
        ]
        if missing_camera_ids:
            raise RuntimeError(
                "缺少逻辑相机配置，请先运行 scripts/init_test_data.py: "
                + ", ".join(missing_camera_ids)
            )

        # 逐条检查已有标定，相同内容跳过，不同内容或版本冲突直接拒绝覆盖
        for record in records:
            calibration_id = str(record["calibration_id"])
            existing = session.get(CameraCalibration, calibration_id)
            if existing is not None:
                if not calibration_records_match(existing, record):
                    raise RuntimeError(
                        f"标定已存在且内容不同，拒绝覆盖历史版本: {calibration_id}"
                    )
                skipped.append(calibration_id)
                continue

            same_version = session.scalar(
                select(CameraCalibration).where(
                    CameraCalibration.camera_id == str(record["camera_id"]),
                    CameraCalibration.version == int(record["version"]),
                )
            )
            if same_version is not None:
                raise RuntimeError(
                    f"相机 {record['camera_id']} 的版本 {record['version']} 已被 "
                    f"{same_version.calibration_id} 占用"
                )

            active_calibration = session.scalar(
                select(CameraCalibration).where(
                    CameraCalibration.camera_id == str(record["camera_id"]),
                    CameraCalibration.is_active.is_(True),
                )
            )
            if active_calibration is not None:
                raise RuntimeError(
                    f"相机 {record['camera_id']} 已存在其他有效标定版本: "
                    f"{active_calibration.calibration_id}"
                )

            session.add(CameraCalibration(**record))
            inserted.append(calibration_id)

        session.commit()

    return {"inserted": inserted, "skipped": skipped}


# 解析命令行参数并执行标定导入
def main() -> None:
    parser = argparse.ArgumentParser(description="导入 WILDTRACK C2/C5/C6 标定参数。")
    parser.add_argument(
        "--calibration-dir",
        type=Path,
        default=DEFAULT_WILDTRACK_CALIBRATION_DIR,
        help="WILDTRACK calibrations 目录路径",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="SQLAlchemy 数据库地址，默认读取 CROWDLENS_DATABASE_URL 或本地文件",
    )
    arguments = parser.parse_args()

    resolved_url = get_database_url(arguments.database_url)
    engine = create_database_engine(resolved_url)
    session_factory = create_database_session_factory(engine)
    try:
        summary = import_wildtrack_calibrations(arguments.calibration_dir, session_factory)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        raise SystemExit(f"标定导入失败: {error}") from error

    print(f"标定导入完成: 新增 {len(summary['inserted'])}，跳过已存在 {len(summary['skipped'])}")
    for calibration_id in summary["inserted"]:
        print(f"  新增 {calibration_id}")
    for calibration_id in summary["skipped"]:
        print(f"  跳过 {calibration_id}")


if __name__ == "__main__":
    main()
