"""逻辑相机接口请求模型。"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, field_validator, model_validator

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


# 校验三元位置向量均为有限数值
def validate_position(value: list[float]) -> list[float]:
    if len(value) != 3 or any(not math.isfinite(item) for item in value):
        raise ValueError("install_position 必须是 3 个有限数值 [x_m, y_m, z_m]")
    return value


# 校验相机可见区域多边形顶点
def validate_visible_polygon(
    value: list[tuple[float, float]] | None,
) -> list[tuple[float, float]] | None:
    if value is None:
        return value
    for x_value, y_value in value:
        if not math.isfinite(x_value) or not math.isfinite(y_value):
            raise ValueError("visible_polygon 包含非有限数值")
    return value


# 相机安装姿态角度（度）
class CameraPosePayload(BaseModel):
    yaw_deg: float | None = Field(default=None, description="水平朝向角（度）")
    pitch_deg: float | None = Field(default=None, description="俯仰角（度）")
    roll_deg: float | None = Field(default=None, description="翻滚角（度）")

    # 校验姿态角度有限且至少提供一项
    @model_validator(mode="after")
    def validate_pose(self):
        values = [self.yaw_deg, self.pitch_deg, self.roll_deg]
        if all(item is None for item in values):
            raise ValueError("pose 至少需要提供 yaw_deg、pitch_deg、roll_deg 之一")
        if any(item is not None and not math.isfinite(item) for item in values):
            raise ValueError("pose 包含非有限数值")
        return self


# 创建逻辑相机请求体
class CameraCreateRequest(BaseModel):
    camera_id: str = Field(pattern=IDENTIFIER_PATTERN, description="逻辑相机唯一标识")
    scene_id: str = Field(pattern=IDENTIFIER_PATTERN, description="所属场景标识")
    name: str = Field(min_length=1, max_length=128, description="相机名称")
    enabled: bool = Field(default=True, description="是否启用")
    install_position: list[float] | None = Field(
        default=None, description="安装位置 [x_m, y_m, z_m]"
    )
    pose: CameraPosePayload | None = Field(default=None, description="安装姿态角")
    fov_deg: float | None = Field(default=None, gt=0, le=180, description="水平视场角")
    visible_polygon: list[tuple[float, float]] | None = Field(
        default=None, min_length=3, description="可见地面多边形 [[x_m, y_m], ...]"
    )

    # 校验安装位置向量
    @field_validator("install_position")
    @classmethod
    def validate_install_position(cls, value: list[float] | None):
        return validate_position(value) if value is not None else value

    # 校验可见地面多边形
    @field_validator("visible_polygon")
    @classmethod
    def validate_visible_area(cls, value: list[tuple[float, float]] | None):
        return validate_visible_polygon(value)


# 更新逻辑相机请求体
class CameraUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    enabled: bool | None = None
    install_position: list[float] | None = None
    pose: CameraPosePayload | None = None
    fov_deg: float | None = Field(default=None, gt=0, le=180)
    visible_polygon: list[tuple[float, float]] | None = Field(default=None, min_length=3)

    # 校验安装位置向量
    @field_validator("install_position")
    @classmethod
    def validate_install_position(cls, value: list[float] | None):
        return validate_position(value) if value is not None else value

    # 校验可见地面多边形
    @field_validator("visible_polygon")
    @classmethod
    def validate_visible_area(cls, value: list[tuple[float, float]] | None):
        return validate_visible_polygon(value)
