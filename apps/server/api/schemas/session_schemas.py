"""采集会话接口请求模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


# 创建采集会话请求体
class SessionCreateRequest(BaseModel):
    session_id: str = Field(pattern=IDENTIFIER_PATTERN, description="会话唯一标识")
    scene_id: str = Field(pattern=IDENTIFIER_PATTERN, description="所属场景")
    name: str = Field(min_length=1, max_length=128, description="会话名称")
    source: Literal["simulation", "camera"] = Field(description="采集来源")
    expected_camera_ids: list[str] = Field(
        min_length=1, description="预期视角相机 ID 列表"
    )
    capture_interval_ms: int | None = Field(default=None, gt=0)
    status: Literal["active", "ended"] = Field(default="active")
    started_at: datetime | None = None
    ended_at: datetime | None = None


# 更新采集会话请求体
class SessionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    expected_camera_ids: list[str] | None = Field(default=None, min_length=1)
    capture_interval_ms: int | None = Field(default=None, gt=0)
    status: Literal["active", "ended"] | None = None
