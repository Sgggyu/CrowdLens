"""采集会话与同步批次查询接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.dependencies import get_database_session, get_object_storage
from api.schemas.session_schemas import (
    SessionCreateRequest,
    SessionUpdateRequest,
)
from service import batch_service, session_service
from storage.base import ObjectStorage

router = APIRouter(prefix="/api/v1", tags=["会话与批次"])


# 列出采集会话
@router.get("/sessions", summary="列出采集会话")
def list_sessions(
    scene_id: str | None = Query(default=None, description="按场景过滤"),
    database_session: Session = Depends(get_database_session),
) -> list[dict]:
    return session_service.list_sessions(database_session, scene_id)


# 创建采集会话
@router.post("/sessions", status_code=201, summary="创建采集会话")
def create_session(
    request_body: SessionCreateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return session_service.create_session(database_session, request_body.model_dump())


# 查询单个采集会话
@router.get("/sessions/{session_id}", summary="查询采集会话详情")
def get_session(
    session_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return session_service.get_session(database_session, session_id)


# 更新采集会话
@router.patch("/sessions/{session_id}", summary="更新采集会话")
def update_session(
    session_id: str,
    request_body: SessionUpdateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return session_service.update_session(
        database_session, session_id, request_body.model_dump(exclude_unset=True)
    )


# 删除尚无批次的采集会话
@router.delete("/sessions/{session_id}", summary="删除采集会话")
def delete_session(
    session_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return session_service.delete_session(database_session, session_id)


# 列出会话下的同步批次
@router.get("/sessions/{session_id}/batches", summary="列出同步批次")
def list_batches(
    session_id: str, database_session: Session = Depends(get_database_session)
) -> list[dict]:
    return batch_service.list_batches(database_session, session_id)


# 查询单个同步批次详情
@router.get("/sessions/{session_id}/batches/{batch_id}", summary="查询同步批次详情")
def get_batch(
    session_id: str,
    batch_id: str,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return batch_service.get_batch(database_session, session_id, batch_id)


# 清理会话下全部批次及相关图片、检测、融合与告警记录
@router.delete("/sessions/{session_id}/batches", summary="清理会话下全部批次")
def clear_batches(
    session_id: str,
    database_session: Session = Depends(get_database_session),
    storage: ObjectStorage = Depends(get_object_storage),
) -> dict:
    return batch_service.clear_session_batches(database_session, storage, session_id)
