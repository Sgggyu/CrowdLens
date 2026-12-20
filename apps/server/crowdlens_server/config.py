"""Server 路径与数据库配置。"""

from __future__ import annotations

import os
from pathlib import Path

SERVER_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = SERVER_ROOT.parents[1]
DEFAULT_DATABASE_PATH = SERVER_ROOT / "data" / "crowdlens.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DEFAULT_DATABASE_PATH}"
DATABASE_URL_ENV_NAME = "CROWDLENS_DATABASE_URL"
DEFAULT_WILDTRACK_CALIBRATION_DIR = (
    PROJECT_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "calibrations"
)


# 按显式参数、环境变量、默认文件路径的优先级获取数据库地址
def get_database_url(database_url: str | None = None) -> str:
    if database_url:
        return database_url
    environment_url = os.environ.get(DATABASE_URL_ENV_NAME)
    if environment_url:
        return environment_url
    return DEFAULT_DATABASE_URL
