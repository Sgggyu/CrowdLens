"""场景接口请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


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


# 更新场景请求体
class SceneUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    world_origin_x_m: float | None = None
    world_origin_y_m: float | None = None
    width_m: float | None = Field(default=None, gt=0)
    height_m: float | None = Field(default=None, gt=0)
    alarm_threshold: int | None = Field(default=None, ge=0)
