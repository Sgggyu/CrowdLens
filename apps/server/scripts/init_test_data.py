"""初始化 Phase 2.1 场景、逻辑相机、会话与批次示例数据。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import inspect

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from crowdlens_server.database.base import (  # noqa: E402
    create_database_engine,
    create_database_session_factory,
)
from crowdlens_server.database.models import (  # noqa: E402
    Camera,
    CaptureBatch,
    CaptureSession,
    Scene,
)
from crowdlens_server.time_utils import get_utc_now  # noqa: E402

DEFAULT_SCENE_ID = "SCENE_ETH"
DEFAULT_SESSION_ID = "SESSION_WILDTRACK"
DEFAULT_BATCH_ID = "BATCH_00000000"
WILDTRACK_CAMERAS = (
    ("CAM_002", "Camera 2 · c2"),
    ("CAM_005", "Camera 5 · c5"),
    ("CAM_006", "Camera 6 · c6"),
)


# 初始化测试基础数据并返回新增与跳过数量
def init_test_data(session_factory) -> dict[str, int]:
    summary = {"scene": 0, "camera": 0, "session": 0, "batch": 0}

    with session_factory() as session:
        # 创建 WILDTRACK 场景，世界坐标原点与范围对应标注网格
        scene = session.get(Scene, DEFAULT_SCENE_ID)
        if scene is None:
            scene = Scene(
                scene_id=DEFAULT_SCENE_ID,
                name="WILDTRACK ETH 场景",
                description=(
                    "WILDTRACK 公开数据集场景；世界坐标原点 (-3, -9) m，"
                    "范围 12m×36m，地面 Z=0，单位米"
                ),
                world_origin_x_m=-3.0,
                world_origin_y_m=-9.0,
                coordinate_unit="m",
                width_m=12.0,
                height_m=36.0,
                alarm_threshold=30,
            )
            session.add(scene)
            session.flush()
            summary["scene"] = 1

        # 创建 c2、c5、c6 对应的逻辑相机视角
        for camera_id, camera_name in WILDTRACK_CAMERAS:
            if session.get(Camera, camera_id) is None:
                session.add(
                    Camera(
                        camera_id=camera_id,
                        scene_id=DEFAULT_SCENE_ID,
                        name=camera_name,
                        enabled=True,
                    )
                )
                session.flush()
                summary["camera"] += 1

        # 创建 WILDTRACK 采集会话，补足 Phase 1 协议未提供的生命周期配置
        if session.get(CaptureSession, DEFAULT_SESSION_ID) is None:
            session.add(
                CaptureSession(
                    session_id=DEFAULT_SESSION_ID,
                    scene_id=DEFAULT_SCENE_ID,
                    name="WILDTRACK C2/C5/C6 采集",
                    source="simulation",
                    expected_camera_ids=[camera_id for camera_id, _ in WILDTRACK_CAMERAS],
                    capture_interval_ms=1000,
                    status="active",
                    started_at=get_utc_now(),
                    ended_at=None,
                )
            )
            session.flush()
            summary["session"] = 1

        # 创建首个同步批次示例，预期视角继承会话配置
        existing_batch = session.get(CaptureBatch, (DEFAULT_SESSION_ID, DEFAULT_BATCH_ID))
        if existing_batch is None:
            session.add(
                CaptureBatch(
                    session_id=DEFAULT_SESSION_ID,
                    batch_id=DEFAULT_BATCH_ID,
                    sequence=0,
                    expected_camera_ids=None,
                    scheduled_at=None,
                    status="pending",
                    completed_at=None,
                )
            )
            summary["batch"] = 1

        session.commit()

    return summary


# 解析命令行参数并执行测试数据初始化
def main() -> None:
    parser = argparse.ArgumentParser(description="初始化 Phase 2.1 测试基础数据。")
    parser.add_argument(
        "--database-url",
        default=None,
        help="SQLAlchemy 数据库地址，默认读取 CROWDLENS_DATABASE_URL 或本地文件",
    )
    arguments = parser.parse_args()

    engine = create_database_engine(arguments.database_url)
    if not inspect(engine).has_table("scene"):
        raise SystemExit(
            "数据库尚未执行迁移，请先在 apps/server 目录执行: "
            ".venv/bin/alembic upgrade head"
        )

    session_factory = create_database_session_factory(engine)
    summary = init_test_data(session_factory)
    print(
        f"基础数据初始化完成: 新增 scene={summary['scene']} camera={summary['camera']} "
        f"session={summary['session']} batch={summary['batch']}（已存在项保持不变）"
    )


if __name__ == "__main__":
    main()
