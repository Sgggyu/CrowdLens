"""增加 Phase 3 融合与告警表及场景/相机配置字段

Revision ID: 0002_phase3_fusion
Revises: 0001_initial_schema
Create Date: 2026-12-23 11:05:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from database.types import UTCDateTime


revision = "0002_phase3_fusion"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


# 为场景与相机补充融合配置字段并创建融合结果、告警表
def upgrade() -> None:
    # 为场景增加网格分辨率与区域多边形配置（SQLite 直接加列，取值范围由接口校验）
    op.add_column(
        "scene",
        sa.Column(
            "grid_resolution_m", sa.Float(), server_default=sa.text("0.5"), nullable=False
        ),
    )
    op.add_column("scene", sa.Column("regions", sa.JSON(), nullable=True))

    # 为逻辑相机增加安装位置、姿态、视场角与可见区域配置
    op.add_column("camera", sa.Column("install_position", sa.JSON(), nullable=True))
    op.add_column("camera", sa.Column("pose", sa.JSON(), nullable=True))
    op.add_column("camera", sa.Column("fov_deg", sa.Float(), nullable=True))
    op.add_column("camera", sa.Column("visible_polygon", sa.JSON(), nullable=True))

    # 创建融合结果表，密度网格随融合结果以 JSON 保存
    op.create_table(
        "fusion_result",
        sa.Column("fusion_id", sa.String(length=36), nullable=False),
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("config_hash", sa.String(length=64), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("person_count", sa.Integer(), nullable=False),
        sa.Column("fused_positions", sa.JSON(), nullable=False),
        sa.Column("density_grid", sa.JSON(), nullable=False),
        sa.Column("coverage_mask", sa.JSON(), nullable=False),
        sa.Column("region_stats", sa.JSON(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "person_count = json_array_length(fused_positions)",
            name="ck_fusion_person_count_matches_positions",
        ),
        sa.CheckConstraint("person_count >= 0", name="ck_fusion_person_count"),
        sa.CheckConstraint(
            "json_valid(fused_positions) AND json_type(fused_positions) = 'array'",
            name="ck_fusion_positions_array",
        ),
        sa.CheckConstraint(
            "json_valid(density_grid) AND json_type(density_grid) = 'object'",
            name="ck_fusion_density_grid_object",
        ),
        sa.CheckConstraint(
            "json_valid(coverage_mask) AND json_type(coverage_mask) = 'array'",
            name="ck_fusion_coverage_mask_array",
        ),
        sa.CheckConstraint(
            "json_valid(region_stats) AND json_type(region_stats) = 'array'",
            name="ck_fusion_region_stats_array",
        ),
        sa.CheckConstraint(
            "json_valid(options) AND json_type(options) = 'object'",
            name="ck_fusion_options_object",
        ),
        sa.CheckConstraint(
            "json_valid(metadata) AND json_type(metadata) = 'object'",
            name="ck_fusion_metadata_object",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "session_id"],
            ["capture_batch.batch_id", "capture_batch.session_id"],
            name="fk_fusion_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scene_id"], ["scene.scene_id"], name="fk_fusion_scene", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("fusion_id"),
        sa.UniqueConstraint(
            "session_id",
            "batch_id",
            "algorithm_version",
            "config_hash",
            name="uq_fusion_batch_config",
        ),
    )
    with op.batch_alter_table("fusion_result", schema=None) as batch_op:
        batch_op.create_index(
            "ix_fusion_scene_created_at", ["scene_id", "created_at"], unique=False
        )
        batch_op.create_index(
            "ix_fusion_session_batch", ["session_id", "batch_id"], unique=False
        )

    # 创建告警表，同一融合结果最多触发一条告警
    op.create_table(
        "alarm",
        sa.Column("alarm_id", sa.String(length=36), nullable=False),
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("fusion_id", sa.String(length=36), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("person_count", sa.Integer(), nullable=False),
        sa.Column(
            "level",
            sa.String(length=16),
            server_default=sa.text("'warning'"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("acknowledged_at", UTCDateTime(), nullable=True),
        sa.Column("acknowledge_note", sa.Text(), nullable=True),
        sa.CheckConstraint("person_count >= 0", name="ck_alarm_person_count"),
        sa.CheckConstraint("threshold >= 0", name="ck_alarm_threshold"),
        sa.CheckConstraint(
            "level IN ('warning', 'critical')", name="ck_alarm_level"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'acknowledged')", name="ck_alarm_status"
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "session_id"],
            ["capture_batch.batch_id", "capture_batch.session_id"],
            name="fk_alarm_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fusion_id"],
            ["fusion_result.fusion_id"],
            name="fk_alarm_fusion",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scene_id"], ["scene.scene_id"], name="fk_alarm_scene", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("alarm_id"),
        sa.UniqueConstraint("fusion_id", name="uq_alarm_fusion"),
    )
    with op.batch_alter_table("alarm", schema=None) as batch_op:
        batch_op.create_index(
            "ix_alarm_scene_status_created_at",
            ["scene_id", "status", "created_at"],
            unique=False,
        )


# 删除 Phase 3 新增表与配置字段
def downgrade() -> None:
    with op.batch_alter_table("alarm", schema=None) as batch_op:
        batch_op.drop_index("ix_alarm_scene_status_created_at")
    op.drop_table("alarm")

    with op.batch_alter_table("fusion_result", schema=None) as batch_op:
        batch_op.drop_index("ix_fusion_session_batch")
        batch_op.drop_index("ix_fusion_scene_created_at")
    op.drop_table("fusion_result")

    op.drop_column("camera", "visible_polygon")
    op.drop_column("camera", "fov_deg")
    op.drop_column("camera", "pose")
    op.drop_column("camera", "install_position")
    op.drop_column("scene", "regions")
    op.drop_column("scene", "grid_resolution_m")
