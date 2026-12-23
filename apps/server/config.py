"""Server 路径、数据库、MinIO 与上传限制配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SERVER_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = SERVER_ROOT.parents[1]
DEFAULT_DATABASE_PATH = SERVER_ROOT / "data" / "crowdlens.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DEFAULT_DATABASE_PATH}"
DATABASE_URL_ENV_NAME = "CROWDLENS_DATABASE_URL"
DEFAULT_WILDTRACK_CALIBRATION_DIR = (
    PROJECT_ROOT / "datasets" / "wildtrack" / "Wildtrack_dataset" / "calibrations"
)
DEFAULT_CAPTURE_SCHEMA_PATH = (
    PROJECT_ROOT / "packages" / "contracts" / "capture.schema.json"
)

DEFAULT_MINIO_ENDPOINT = "127.0.0.1:9000"
DEFAULT_MINIO_ACCESS_KEY = "crowdlens"
DEFAULT_MINIO_SECRET_KEY = "crowdlens123456"
DEFAULT_MINIO_BUCKET = "crowdlens-raw"
DEFAULT_MINIO_SECURE = False
DEFAULT_PRESIGN_EXPIRE_SECONDS = 300
MINIO_ENDPOINT_ENV_NAME = "CROWDLENS_MINIO_ENDPOINT"
MINIO_ACCESS_KEY_ENV_NAME = "CROWDLENS_MINIO_ACCESS_KEY"
MINIO_SECRET_KEY_ENV_NAME = "CROWDLENS_MINIO_SECRET_KEY"
MINIO_BUCKET_ENV_NAME = "CROWDLENS_MINIO_BUCKET"
MINIO_SECURE_ENV_NAME = "CROWDLENS_MINIO_SECURE"

DEFAULT_UPLOAD_MAX_BYTES = 20 * 1024 * 1024
DEFAULT_UPLOAD_MAX_PIXELS = 40_000_000
UPLOAD_MAX_BYTES_ENV_NAME = "CROWDLENS_UPLOAD_MAX_BYTES"
AUTO_DETECT_ENV_NAME = "CROWDLENS_AUTO_DETECT"
DEFAULT_AUTO_DETECT = True
DEFAULT_WEIGHTS_ENV_NAME = "CROWDLENS_YOLO_WEIGHTS"


# 保存 MinIO 连接与 Bucket 配置
@dataclass(frozen=True)
class MinioConfig:
    endpoint: str
    access_key: str
    secret_key: str
    bucket: str
    secure: bool
    presign_expire_seconds: int = DEFAULT_PRESIGN_EXPIRE_SECONDS


# 按显式参数、环境变量、默认文件路径的优先级获取数据库地址
def get_database_url(database_url: str | None = None) -> str:
    if database_url:
        return database_url
    environment_url = os.environ.get(DATABASE_URL_ENV_NAME)
    if environment_url:
        return environment_url
    return DEFAULT_DATABASE_URL


# 读取布尔型环境变量
def read_boolean_environment(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# 按环境变量与默认值组装 MinIO 配置
def get_minio_config() -> MinioConfig:
    return MinioConfig(
        endpoint=os.environ.get(MINIO_ENDPOINT_ENV_NAME, DEFAULT_MINIO_ENDPOINT),
        access_key=os.environ.get(MINIO_ACCESS_KEY_ENV_NAME, DEFAULT_MINIO_ACCESS_KEY),
        secret_key=os.environ.get(MINIO_SECRET_KEY_ENV_NAME, DEFAULT_MINIO_SECRET_KEY),
        bucket=os.environ.get(MINIO_BUCKET_ENV_NAME, DEFAULT_MINIO_BUCKET),
        secure=read_boolean_environment(MINIO_SECURE_ENV_NAME, DEFAULT_MINIO_SECURE),
    )


# 获取单张上传图片允许的最大字节数
def get_upload_max_bytes() -> int:
    raw_value = os.environ.get(UPLOAD_MAX_BYTES_ENV_NAME)
    if raw_value:
        return int(raw_value)
    return DEFAULT_UPLOAD_MAX_BYTES


# 获取单张图片允许的最大像素数量
def get_upload_max_pixels() -> int:
    return DEFAULT_UPLOAD_MAX_PIXELS


# 判断图片接收成功后是否立即执行单图检测
def get_auto_detect_enabled() -> bool:
    return read_boolean_environment(AUTO_DETECT_ENV_NAME, DEFAULT_AUTO_DETECT)


# 获取显式指定的 YOLO 权重路径
DEFAULT_FINETUNED_WEIGHTS_PATH = (
    PROJECT_ROOT / "packages" / "detection-engine" / "weights" / "crowdlens_wildtrack_dense.pt"
)


def get_detection_weights_path() -> Path | None:
    raw_value = os.environ.get(DEFAULT_WEIGHTS_ENV_NAME)
    if raw_value:
        return Path(raw_value).expanduser().resolve()
    if DEFAULT_FINETUNED_WEIGHTS_PATH.is_file():
        return DEFAULT_FINETUNED_WEIGHTS_PATH
    return None

DEFAULT_AUTO_FUSION = True
AUTO_FUSION_ENV_NAME = "CROWDLENS_AUTO_FUSION"
DEFAULT_MQTT_ENABLED = True
MQTT_ENABLED_ENV_NAME = "CROWDLENS_MQTT_ENABLED"
DEFAULT_MQTT_HOST = "127.0.0.1"
MQTT_HOST_ENV_NAME = "CROWDLENS_MQTT_HOST"
DEFAULT_MQTT_PORT = 1883
MQTT_PORT_ENV_NAME = "CROWDLENS_MQTT_PORT"
DEFAULT_MQTT_TOPIC_PREFIX = "crowdlens/v1"
MQTT_TOPIC_PREFIX_ENV_NAME = "CROWDLENS_MQTT_TOPIC_PREFIX"


# 判断图片所属批次完整后是否自动触发融合
def get_auto_fusion_enabled() -> bool:
    return read_boolean_environment(AUTO_FUSION_ENV_NAME, DEFAULT_AUTO_FUSION)


# 判断是否向 MQTT Broker 发布融合与告警通知
def get_mqtt_enabled() -> bool:
    return read_boolean_environment(MQTT_ENABLED_ENV_NAME, DEFAULT_MQTT_ENABLED)


# 获取 MQTT Broker 主机地址
def get_mqtt_host() -> str:
    return os.environ.get(MQTT_HOST_ENV_NAME, DEFAULT_MQTT_HOST)


# 获取 MQTT Broker 端口
def get_mqtt_port() -> int:
    return int(os.environ.get(MQTT_PORT_ENV_NAME, str(DEFAULT_MQTT_PORT)))


# 获取 MQTT 主题命名空间前缀
def get_mqtt_topic_prefix() -> str:
    return os.environ.get(MQTT_TOPIC_PREFIX_ENV_NAME, DEFAULT_MQTT_TOPIC_PREFIX).rstrip("/")


DEFAULT_YOLO_CONFIDENCE = 0.35
DEFAULT_FINETUNED_YOLO_CONFIDENCE = 0.20
DEFAULT_YOLO_IOU = 0.45
DEFAULT_YOLO_IMGSZ = 640
DEFAULT_YOLO_MAX_DET = 300
DEFAULT_YOLO_DEVICE = "cpu"


# 获取默认检测置信度：使用 WILDTRACK 微调权重时采用更偏向密集召回的阈值
def get_default_yolo_confidence() -> float:
    weights_path = get_detection_weights_path()
    if weights_path is not None and weights_path.name == DEFAULT_FINETUNED_WEIGHTS_PATH.name:
        return DEFAULT_FINETUNED_YOLO_CONFIDENCE
    return DEFAULT_YOLO_CONFIDENCE


# 读取单图检测推理参数（服务层固定配置，不通过 API 覆盖）
def get_detection_inference_settings() -> dict[str, object]:
    return {
        "confidence": float(
            os.environ.get("CROWDLENS_YOLO_CONFIDENCE", str(get_default_yolo_confidence()))
        ),
        "iou": float(os.environ.get("CROWDLENS_YOLO_IOU", str(DEFAULT_YOLO_IOU))),
        "imgsz": int(os.environ.get("CROWDLENS_YOLO_IMGSZ", str(DEFAULT_YOLO_IMGSZ))),
        "max_det": int(
            os.environ.get("CROWDLENS_YOLO_MAX_DET", str(DEFAULT_YOLO_MAX_DET))
        ),
        "device": os.environ.get("CROWDLENS_YOLO_DEVICE", DEFAULT_YOLO_DEVICE),
    }
