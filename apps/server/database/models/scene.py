"""场景 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, Float, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base
from database.types import UTCDateTime
from time_utils import get_utc_now


# 管理独立物理监控场景
class Scene(Base):
    __tablename__ = "scene"
    __table_args__ = (
        CheckConstraint("coordinate_unit = 'm'", name="ck_scene_coordinate_unit"),
        CheckConstraint("width_m > 0", name="ck_scene_width_positive"),
        CheckConstraint("height_m > 0", name="ck_scene_height_positive"),
        CheckConstraint(
            "alarm_threshold IS NULL OR alarm_threshold >= 0",
            name="ck_scene_alarm_threshold",
        ),
    )

    scene_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    world_origin_x_m: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default=text("0")
    )
    world_origin_y_m: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default=text("0")
    )
    coordinate_unit: Mapped[str] = mapped_column(
        String(16), nullable=False, default="m", server_default=text("'m'")
    )
    width_m: Mapped[float] = mapped_column(Float, nullable=False)
    height_m: Mapped[float] = mapped_column(Float, nullable=False)
    alarm_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grid_resolution_m: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.5, server_default=text("0.5")
    )
    regions: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now, onupdate=get_utc_now
    )
