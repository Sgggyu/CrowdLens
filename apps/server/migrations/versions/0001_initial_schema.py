"""创建 Phase 2.1 七张核心业务表与约束触发器

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19 20:11:36.512654
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from crowdlens_server.database.types import UTCDateTime


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


# 创建七张核心业务表、索引、约束与触发器
def upgrade() -> None:
    # 建立场景与逻辑相机表
    op.create_table(
        "scene",
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "world_origin_x_m", sa.Float(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "world_origin_y_m", sa.Float(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "coordinate_unit",
            sa.String(length=16),
            server_default=sa.text("'m'"),
            nullable=False,
        ),
        sa.Column("width_m", sa.Float(), nullable=False),
        sa.Column("height_m", sa.Float(), nullable=False),
        sa.Column("alarm_threshold", sa.Integer(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint("coordinate_unit = 'm'", name="ck_scene_coordinate_unit"),
        sa.CheckConstraint(
            "alarm_threshold IS NULL OR alarm_threshold >= 0",
            name="ck_scene_alarm_threshold",
        ),
        sa.CheckConstraint("height_m > 0", name="ck_scene_height_positive"),
        sa.CheckConstraint("width_m > 0", name="ck_scene_width_positive"),
        sa.PrimaryKeyConstraint("scene_id"),
    )
    op.create_table(
        "camera",
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column(
            "enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False
        ),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint("enabled IN (0, 1)", name="ck_camera_enabled"),
        sa.ForeignKeyConstraint(
            ["scene_id"],
            ["scene.scene_id"],
            name="fk_camera_scene",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("camera_id"),
    )
    with op.batch_alter_table("camera", schema=None) as batch_op:
        batch_op.create_index("ix_camera_scene_id", ["scene_id"], unique=False)

    # 建立采集会话表
    op.create_table(
        "capture_session",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("expected_camera_ids", sa.JSON(), nullable=False),
        sa.Column("capture_interval_ms", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("started_at", UTCDateTime(), nullable=True),
        sa.Column("ended_at", UTCDateTime(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "json_valid(expected_camera_ids) AND "
            "json_type(expected_camera_ids) = 'array'",
            name="ck_session_expected_cameras_array",
        ),
        sa.CheckConstraint(
            "json_array_length(expected_camera_ids) > 0",
            name="ck_session_expected_cameras_not_empty",
        ),
        sa.CheckConstraint(
            "source IN ('simulation', 'camera')", name="ck_session_source"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'ended')", name="ck_session_status"
        ),
        sa.CheckConstraint(
            "capture_interval_ms IS NULL OR capture_interval_ms > 0",
            name="ck_session_capture_interval_positive",
        ),
        sa.ForeignKeyConstraint(
            ["scene_id"],
            ["scene.scene_id"],
            name="fk_session_scene",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("session_id"),
    )
    with op.batch_alter_table("capture_session", schema=None) as batch_op:
        batch_op.create_index(
            "ix_capture_session_scene_id", ["scene_id"], unique=False
        )

    # 建立版本化相机标定表与单有效版本部分唯一索引
    op.create_table(
        "camera_calibration",
        sa.Column("calibration_id", sa.String(length=64), nullable=False),
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("image_width", sa.Integer(), nullable=False),
        sa.Column("image_height", sa.Integer(), nullable=False),
        sa.Column("intrinsic_matrix", sa.JSON(), nullable=False),
        sa.Column("distortion_coeffs", sa.JSON(), nullable=False),
        sa.Column("rotation_matrix", sa.JSON(), nullable=False),
        sa.Column("translation_vector", sa.JSON(), nullable=False),
        sa.Column("homography_matrix", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=255), nullable=False),
        sa.Column("coordinate_unit", sa.String(length=16), nullable=False),
        sa.Column("world_coordinate_note", sa.Text(), nullable=False),
        sa.Column("distortion_note", sa.Text(), nullable=False),
        sa.Column("preprocessing_note", sa.Text(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "image_height > 0", name="ck_calibration_image_height_positive"
        ),
        sa.CheckConstraint(
            "image_width > 0", name="ck_calibration_image_width_positive"
        ),
        sa.CheckConstraint("is_active IN (0, 1)", name="ck_calibration_is_active"),
        sa.CheckConstraint("version >= 1", name="ck_calibration_version_positive"),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["camera.camera_id"],
            name="fk_calibration_camera",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("calibration_id"),
        sa.UniqueConstraint(
            "camera_id", "calibration_id", name="uq_camera_calibration_camera_id"
        ),
        sa.UniqueConstraint(
            "camera_id", "version", name="uq_camera_calibration_camera_version"
        ),
    )
    with op.batch_alter_table("camera_calibration", schema=None) as batch_op:
        batch_op.create_index(
            "uq_camera_calibration_active_camera",
            ["camera_id"],
            unique=True,
            sqlite_where=sa.text("is_active = 1"),
        )

    # 建立同步批次表
    op.create_table(
        "capture_batch",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("expected_camera_ids", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("scheduled_at", UTCDateTime(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("completed_at", UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "expected_camera_ids IS NULL OR "
            "(json_valid(expected_camera_ids) AND "
            "json_type(expected_camera_ids) = 'array')",
            name="ck_batch_expected_cameras_array",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'complete')", name="ck_batch_status"
        ),
        sa.CheckConstraint(
            "sequence >= 0", name="ck_batch_sequence_non_negative"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["capture_session.session_id"],
            name="fk_batch_session",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("session_id", "batch_id"),
    )
    with op.batch_alter_table("capture_batch", schema=None) as batch_op:
        batch_op.create_index(
            "ix_capture_batch_session_sequence",
            ["session_id", "sequence"],
            unique=False,
        )

    # 建立原始图片元数据表
    op.create_table(
        "photo",
        sa.Column("capture_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column("calibration_id", sa.String(length=64), nullable=True),
        sa.Column("captured_at", UTCDateTime(), nullable=False),
        sa.Column("sent_at", UTCDateTime(), nullable=False),
        sa.Column("received_at", UTCDateTime(), nullable=False),
        sa.Column("source_frame_id", sa.String(length=64), nullable=True),
        sa.Column("source_timestamp", UTCDateTime(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("object_key", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("schema_version", sa.String(length=16), nullable=False),
        sa.CheckConstraint("format = 'jpeg'", name="ck_photo_format_jpeg"),
        sa.CheckConstraint("height > 0", name="ck_photo_height_positive"),
        sa.CheckConstraint("length(sha256) = 64", name="ck_photo_sha256_length"),
        sa.CheckConstraint(
            "sha256 = lower(sha256)", name="ck_photo_sha256_lowercase"
        ),
        sa.CheckConstraint(
            "size_bytes > 0", name="ck_photo_size_bytes_positive"
        ),
        sa.CheckConstraint("width > 0", name="ck_photo_width_positive"),
        sa.ForeignKeyConstraint(
            ["camera_id", "calibration_id"],
            [
                "camera_calibration.camera_id",
                "camera_calibration.calibration_id",
            ],
            name="fk_photo_calibration",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["camera.camera_id"],
            name="fk_photo_camera",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "batch_id"],
            ["capture_batch.session_id", "capture_batch.batch_id"],
            name="fk_photo_batch",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("capture_id"),
        sa.UniqueConstraint("object_key", name="uq_photo_object_key"),
        sa.UniqueConstraint(
            "session_id",
            "batch_id",
            "camera_id",
            name="uq_photo_batch_camera",
        ),
    )
    with op.batch_alter_table("photo", schema=None) as batch_op:
        batch_op.create_index(
            "ix_photo_camera_captured_at",
            ["camera_id", "captured_at"],
            unique=False,
        )
        batch_op.create_index(
            "ix_photo_captured_at", ["captured_at"], unique=False
        )

    # 建立单图检测结果表
    op.create_table(
        "detection_result",
        sa.Column("detection_id", sa.String(length=36), nullable=False),
        sa.Column("capture_id", sa.String(length=36), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("config_hash", sa.String(length=64), nullable=False),
        sa.Column("inference_config", sa.JSON(), nullable=False),
        sa.Column("boxes", sa.JSON(), nullable=False),
        sa.Column("person_count", sa.Integer(), nullable=False),
        sa.Column("inference_ms", sa.Float(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "json_valid(boxes) AND json_type(boxes) = 'array'",
            name="ck_detection_boxes_array",
        ),
        sa.CheckConstraint(
            "json_valid(inference_config) AND "
            "json_type(inference_config) = 'object'",
            name="ck_detection_config_object",
        ),
        sa.CheckConstraint(
            "inference_ms >= 0", name="ck_detection_inference_ms"
        ),
        sa.CheckConstraint(
            "length(config_hash) = 64", name="ck_detection_config_hash_length"
        ),
        sa.CheckConstraint(
            "person_count = json_array_length(boxes)",
            name="ck_detection_person_count_matches_boxes",
        ),
        sa.CheckConstraint("person_count >= 0", name="ck_detection_person_count"),
        sa.ForeignKeyConstraint(
            ["capture_id"],
            ["photo.capture_id"],
            name="fk_detection_photo",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("detection_id"),
        sa.UniqueConstraint(
            "capture_id",
            "model_version",
            "config_hash",
            name="uq_detection_capture_model_config",
        ),
    )
    with op.batch_alter_table("detection_result", schema=None) as batch_op:
        batch_op.create_index(
            "ix_detection_model_config",
            ["model_version", "config_hash"],
            unique=False,
        )

    # 阻止覆盖已被历史图片引用的标定参数，允许切换 is_active 等非参数状态
    op.execute(
        """
        CREATE TRIGGER trg_camera_calibration_guard_referenced_update
        BEFORE UPDATE ON camera_calibration
        WHEN EXISTS (
            SELECT 1 FROM photo
            WHERE photo.camera_id = OLD.camera_id
              AND photo.calibration_id = OLD.calibration_id
        )
        AND (
            NEW.calibration_id IS NOT OLD.calibration_id
            OR NEW.camera_id IS NOT OLD.camera_id
            OR NEW.version IS NOT OLD.version
            OR NEW.image_width IS NOT OLD.image_width
            OR NEW.image_height IS NOT OLD.image_height
            OR NEW.intrinsic_matrix IS NOT OLD.intrinsic_matrix
            OR NEW.distortion_coeffs IS NOT OLD.distortion_coeffs
            OR NEW.rotation_matrix IS NOT OLD.rotation_matrix
            OR NEW.translation_vector IS NOT OLD.translation_vector
            OR NEW.homography_matrix IS NOT OLD.homography_matrix
        )
        BEGIN
            SELECT RAISE(ABORT, 'referenced camera calibration must not be overwritten');
        END;
        """
    )

    # 约束照片所属逻辑相机与采集会话必须位于同一场景
    op.execute(
        """
        CREATE TRIGGER trg_photo_check_scene_insert
        BEFORE INSERT ON photo
        WHEN (
            SELECT scene_id FROM camera WHERE camera_id = NEW.camera_id
        ) IS NOT (
            SELECT scene_id FROM capture_session WHERE session_id = NEW.session_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'camera and session must belong to the same scene');
        END;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_photo_check_scene_update
        BEFORE UPDATE OF camera_id, session_id ON photo
        WHEN (
            SELECT scene_id FROM camera WHERE camera_id = NEW.camera_id
        ) IS NOT (
            SELECT scene_id FROM capture_session WHERE session_id = NEW.session_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'camera and session must belong to the same scene');
        END;
        """
    )


# 删除触发器、索引与七张核心业务表
def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_photo_check_scene_update")
    op.execute("DROP TRIGGER IF EXISTS trg_photo_check_scene_insert")
    op.execute("DROP TRIGGER IF EXISTS trg_camera_calibration_guard_referenced_update")

    op.drop_table("detection_result")
    op.drop_table("photo")
    op.drop_table("capture_batch")
    op.drop_table("camera_calibration")
    op.drop_table("capture_session")
    op.drop_table("camera")
    op.drop_table("scene")
