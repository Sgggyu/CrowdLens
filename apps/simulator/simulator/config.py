"""Simulator 路径与默认配置。"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = APP_ROOT / "data"
RECEIVE_ROOT = DATA_ROOT / "received"
CACHE_ROOT = DATA_ROOT / "jpeg-cache"
CONFIG_PATH = DATA_ROOT / "config.json"
SCHEMA_PATH = PROJECT_ROOT / "packages" / "contracts" / "capture.schema.json"
STATIC_ROOT = APP_ROOT / "static"
DEFAULT_WILDTRACK_DIR = PROJECT_ROOT / "datasets" / "wildtrack"

DEFAULT_SESSION_ID = "SESSION_WILDTRACK"
DEFAULT_SCENE_ID = "SCENE_ETH"

DEFAULT_INTERVAL_MS = 1000
MIN_INTERVAL_MS = 200
MAX_INTERVAL_MS = 60000
