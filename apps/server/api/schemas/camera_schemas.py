"""逻辑相机接口请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


# 创建逻辑相机请求体
class CameraCreateRequest(BaseModel):
    camera_id: str = Field(pattern=IDENTIFIER_PATTERN, description="逻辑相机唯一标识")
    scene_id: str = Field(pattern=IDENTIFIER_PATTERN, description="所属场景标识")
    name: str = Field(min_length=1, max_length=128, description="相机名称")
    enabled: bool = Field(default=True, description="是否启用")


# 更新逻辑相机请求体
class CameraUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    enabled: bool | None = None
