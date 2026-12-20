"""采集会话、同步批次与照片 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from crowdlens_server.database.base import Base
from crowdlens_server.database.types import UTCDateTime
from crowdlens_server.time_utils import get_utc_now


# 管理一次完整的采集任务
class CaptureSession(Base):
    __tablename__ = "capture_session"
    __table_args__ = (
        CheckConstraint("source IN ('simulation', 'camera')", name="ck_session_source"),
        CheckConstraint("status IN ('active', 'ended')", name="ck_session_status"),
        CheckConstraint(
            "capture_interval_ms IS NULL OR capture_interval_ms > 0",
            name="ck_session_capture_interval_positive",
        ),
        CheckConstraint(
            "json_valid(expected_camera_ids) AND json_type(expected_camera_ids) = 'array'",
            name="ck_session_expected_cameras_array",
        ),
        CheckConstraint(
            "json_array_length(expected_camera_ids) > 0",
            name="ck_session_expected_cameras_not_empty",
        ),
        Index("ix_capture_session_scene_id", "scene_id"),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scene.scene_id", name="fk_session_scene", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_camera_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    capture_interval_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default=text("'active'")
    )
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )


# 管理一次同步采集事件
class CaptureBatch(Base):
    __tablename__ = "capture_batch"
    __table_args__ = (
        CheckConstraint("sequence >= 0", name="ck_batch_sequence_non_negative"),
        CheckConstraint(
            "expected_camera_ids IS NULL OR "
            "(json_valid(expected_camera_ids) AND json_type(expected_camera_ids) = 'array')",
            name="ck_batch_expected_cameras_array",
        ),
        CheckConstraint("status IN ('pending', 'complete')", name="ck_batch_status"),
        Index("ix_capture_batch_session_sequence", "session_id", "sequence"),
    )

    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            "capture_session.session_id", name="fk_batch_session", ondelete="RESTRICT"
        ),
        primary_key=True,
    )
    batch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_camera_ids: Mapped[list[str] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default=text("'pending'")
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


# 管理原始图片元数据与对象存储引用
class Photo(Base):
    __tablename__ = "photo"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "batch_id"],
            ["capture_batch.session_id", "capture_batch.batch_id"],
            name="fk_photo_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["camera_id"],
            ["camera.camera_id"],
            name="fk_photo_camera",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["camera_id", "calibration_id"],
            ["camera_calibration.camera_id", "camera_calibration.calibration_id"],
            name="fk_photo_calibration",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "session_id", "batch_id", "camera_id", name="uq_photo_batch_camera"
        ),
        UniqueConstraint("object_key", name="uq_photo_object_key"),
        CheckConstraint("width > 0", name="ck_photo_width_positive"),
        CheckConstraint("height > 0", name="ck_photo_height_positive"),
        CheckConstraint("format = 'jpeg'", name="ck_photo_format_jpeg"),
        CheckConstraint("size_bytes > 0", name="ck_photo_size_bytes_positive"),
        CheckConstraint("length(sha256) = 64", name="ck_photo_sha256_length"),
        CheckConstraint(
            "sha256 = lower(sha256)", name="ck_photo_sha256_lowercase"
        ),
        Index("ix_photo_camera_captured_at", "camera_id", "captured_at"),
        Index("ix_photo_captured_at", "captured_at"),
    )

    capture_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    camera_id: Mapped[str] = mapped_column(String(64), nullable=False)
    calibration_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    source_frame_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_timestamp: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    object_key: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
