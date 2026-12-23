"""融合结果与告警 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base
from database.types import UTCDateTime
from time_utils import get_utc_now


# 管理单个批次的融合结果与密度网格
class FusionResult(Base):
    __tablename__ = "fusion_result"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "batch_id"],
            ["capture_batch.session_id", "capture_batch.batch_id"],
            name="fk_fusion_batch",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "session_id",
            "batch_id",
            "algorithm_version",
            "config_hash",
            name="uq_fusion_batch_config",
        ),
        CheckConstraint("person_count >= 0", name="ck_fusion_person_count"),
        CheckConstraint(
            "person_count = json_array_length(fused_positions)",
            name="ck_fusion_person_count_matches_positions",
        ),
        CheckConstraint(
            "json_valid(fused_positions) AND json_type(fused_positions) = 'array'",
            name="ck_fusion_positions_array",
        ),
        CheckConstraint(
            "json_valid(density_grid) AND json_type(density_grid) = 'object'",
            name="ck_fusion_density_grid_object",
        ),
        CheckConstraint(
            "json_valid(coverage_mask) AND json_type(coverage_mask) = 'array'",
            name="ck_fusion_coverage_mask_array",
        ),
        CheckConstraint(
            "json_valid(region_stats) AND json_type(region_stats) = 'array'",
            name="ck_fusion_region_stats_array",
        ),
        CheckConstraint(
            "json_valid(options) AND json_type(options) = 'object'",
            name="ck_fusion_options_object",
        ),
        CheckConstraint(
            "json_valid(metadata) AND json_type(metadata) = 'object'",
            name="ck_fusion_metadata_object",
        ),
        Index("ix_fusion_scene_created_at", "scene_id", "created_at"),
        Index("ix_fusion_session_batch", "session_id", "batch_id"),
    )

    fusion_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scene.scene_id", name="fk_fusion_scene", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    options: Mapped[dict] = mapped_column(JSON, nullable=False)
    person_count: Mapped[int] = mapped_column(Integer, nullable=False)
    fused_positions: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    density_grid: Mapped[dict] = mapped_column(JSON, nullable=False)
    coverage_mask: Mapped[list[list[bool]]] = mapped_column(JSON, nullable=False)
    region_stats: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    result_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )


# 管理场景超员阈值触发的告警记录
class Alarm(Base):
    __tablename__ = "alarm"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "batch_id"],
            ["capture_batch.session_id", "capture_batch.batch_id"],
            name="fk_alarm_batch",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("fusion_id", name="uq_alarm_fusion"),
        CheckConstraint("threshold >= 0", name="ck_alarm_threshold"),
        CheckConstraint("person_count >= 0", name="ck_alarm_person_count"),
        CheckConstraint("level IN ('warning', 'critical')", name="ck_alarm_level"),
        CheckConstraint(
            "status IN ('active', 'acknowledged')", name="ck_alarm_status"
        ),
        Index("ix_alarm_scene_status_created_at", "scene_id", "status", "created_at"),
    )

    alarm_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scene.scene_id", name="fk_alarm_scene", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    fusion_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("fusion_result.fusion_id", name="fk_alarm_fusion", ondelete="RESTRICT"),
        nullable=False,
    )
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    person_count: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[str] = mapped_column(
        String(16), nullable=False, default="warning", server_default=text("'warning'")
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    acknowledge_note: Mapped[str | None] = mapped_column(Text, nullable=True)
