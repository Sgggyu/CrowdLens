"""相机标定 ORM 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from crowdlens_server.database.base import Base
from crowdlens_server.database.types import UTCDateTime
from crowdlens_server.time_utils import get_utc_now


# 管理逻辑相机版本化的标定参数
class CameraCalibration(Base):
    __tablename__ = "camera_calibration"
    __table_args__ = (
        UniqueConstraint(
            "camera_id", "version", name="uq_camera_calibration_camera_version"
        ),
        UniqueConstraint(
            "camera_id", "calibration_id", name="uq_camera_calibration_camera_id"
        ),
        CheckConstraint("version >= 1", name="ck_calibration_version_positive"),
        CheckConstraint("image_width > 0", name="ck_calibration_image_width_positive"),
        CheckConstraint(
            "image_height > 0", name="ck_calibration_image_height_positive"
        ),
        CheckConstraint("is_active IN (0, 1)", name="ck_calibration_is_active"),
        Index(
            "uq_camera_calibration_active_camera",
            "camera_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    calibration_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    camera_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("camera.camera_id", name="fk_calibration_camera", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)
    intrinsic_matrix: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    distortion_coeffs: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    rotation_matrix: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    translation_vector: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    homography_matrix: Mapped[list[list[float]] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[str] = mapped_column(String(255), nullable=False)
    coordinate_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    world_coordinate_note: Mapped[str] = mapped_column(Text, nullable=False)
    distortion_note: Mapped[str] = mapped_column(Text, nullable=False)
    preprocessing_note: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=get_utc_now
    )
