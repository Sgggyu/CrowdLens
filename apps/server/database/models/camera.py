"""逻辑相机 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base
from database.types import UTCDateTime
from time_utils import get_utc_now


# 管理场景下的逻辑相机视角
class Camera(Base):
    __tablename__ = "camera"
    __table_args__ = (
        CheckConstraint("enabled IN (0, 1)", name="ck_camera_enabled"),
        Index("ix_camera_scene_id", "scene_id"),
    )

    camera_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scene.scene_id", name="fk_camera_scene", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    install_position: Mapped[list[float] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    pose: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    fov_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    visible_polygon: Mapped[list[list[float]] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now, onupdate=get_utc_now
    )
