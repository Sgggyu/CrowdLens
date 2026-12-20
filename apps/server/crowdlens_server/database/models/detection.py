"""单图检测结果 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from crowdlens_server.database.base import Base
from crowdlens_server.database.types import UTCDateTime
from crowdlens_server.time_utils import get_utc_now


# 保存单张图片的人员检测结果
class DetectionResult(Base):
    __tablename__ = "detection_result"
    __table_args__ = (
        UniqueConstraint(
            "capture_id",
            "model_version",
            "config_hash",
            name="uq_detection_capture_model_config",
        ),
        CheckConstraint(
            "json_valid(boxes) AND json_type(boxes) = 'array'",
            name="ck_detection_boxes_array",
        ),
        CheckConstraint(
            "json_valid(inference_config) AND json_type(inference_config) = 'object'",
            name="ck_detection_config_object",
        ),
        CheckConstraint("person_count >= 0", name="ck_detection_person_count"),
        CheckConstraint(
            "person_count = json_array_length(boxes)",
            name="ck_detection_person_count_matches_boxes",
        ),
        CheckConstraint("inference_ms >= 0", name="ck_detection_inference_ms"),
        CheckConstraint(
            "length(config_hash) = 64", name="ck_detection_config_hash_length"
        ),
        Index("ix_detection_model_config", "model_version", "config_hash"),
    )

    detection_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    capture_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("photo.capture_id", name="fk_detection_photo", ondelete="RESTRICT"),
        nullable=False,
    )
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    inference_config: Mapped[dict] = mapped_column(JSON, nullable=False)
    boxes: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    person_count: Mapped[int] = mapped_column(Integer, nullable=False)
    inference_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
