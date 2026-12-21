"""接口层依赖注入。"""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from service.detection_service import DetectionService
from storage.base import ObjectStorage


# 为单次请求创建并自动关闭数据库会话
def get_database_session(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    database_session = session_factory()
    try:
        yield database_session
    finally:
        database_session.close()


# 获取应用级对象存储实例
def get_object_storage(request: Request) -> ObjectStorage:
    return request.app.state.storage


# 获取应用级检测服务实例
def get_detection_service(request: Request) -> DetectionService:
    return request.app.state.detection_service
