"""场景接口请求模型。"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, field_validator

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


# 校验区域多边形顶点均为有限数值
def validate_polygon_points(value: list[tuple[float, float]]) -> list[tuple[float, float]]:
    for x_value, y_value in value:
        if not math.isfinite(x_value) or not math.isfinite(y_value):
            raise ValueError("多边形顶点包含非有限数值")
    return value


# 场景内的统计区域多边形
class SceneRegionPayload(BaseModel):
    region_id: str = Field(pattern=IDENTIFIER_PATTERN, description="区域唯一标识")
    name: str = Field(default="", max_length=128, description="区域名称")
    polygon: list[tuple[float, float]] = Field(
        min_length=3, description="世界坐标多边形顶点 [[x_m, y_m], ...]"
    )

    # 校验多边形顶点坐标
    @field_validator("polygon")
    @classmethod
    def validate_polygon(cls, value: list[tuple[float, float]]):
        return validate_polygon_points(value)


# 创建场景请求体
class SceneCreateRequest(BaseModel):
    scene_id: str = Field(pattern=IDENTIFIER_PATTERN, description="场景唯一标识")
    name: str = Field(min_length=1, max_length=128, description="场景名称")
    description: str | None = Field(default=None, description="场景说明")
    world_origin_x_m: float = Field(default=0.0, description="世界坐标原点 X（米）")
    world_origin_y_m: float = Field(default=0.0, description="世界坐标原点 Y（米）")
    width_m: float = Field(gt=0, description="场景宽度（米）")
    height_m: float = Field(gt=0, description="场景高度（米）")
    alarm_threshold: int | None = Field(
        default=None, ge=0, description="场景人数告警阈值，可空"
    )
    grid_resolution_m: float = Field(
        default=0.5, gt=0, le=10, description="融合密度网格边长（米）"
    )
    regions: list[SceneRegionPayload] = Field(
        default_factory=list, description="场景统计区域多边形列表"
    )


# 更新场景请求体
class SceneUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    world_origin_x_m: float | None = None
    world_origin_y_m: float | None = None
    width_m: float | None = Field(default=None, gt=0)
    height_m: float | None = Field(default=None, gt=0)
    alarm_threshold: int | None = Field(default=None, ge=0)
    grid_resolution_m: float | None = Field(default=None, gt=0, le=10)
    regions: list[SceneRegionPayload] | None = None
