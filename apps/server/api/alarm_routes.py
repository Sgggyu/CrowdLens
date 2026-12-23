"""告警查询与确认接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.dependencies import get_database_session
from service import alarm_service, analytics_service

router = APIRouter(prefix="/api/v1", tags=["告警与趋势"])


# 告警确认请求体
class AlarmAcknowledgeRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500, description="确认说明")


# 查询告警列表
@router.get("/alarms", summary="分页查询告警列表")
def list_alarms(
    scene_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
    fusion_id: str | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(active|acknowledged)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    database_session: Session = Depends(get_database_session),
) -> dict:
    return alarm_service.list_alarms(
        database_session,
        scene_id=scene_id,
        session_id=session_id,
        batch_id=batch_id,
        fusion_id=fusion_id,
        status=status,
        page=page,
        page_size=page_size,
    )


# 查询单个告警详情
@router.get("/alarms/{alarm_id}", summary="查询告警详情")
def get_alarm(
    alarm_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return alarm_service.get_alarm(database_session, alarm_id)


# 确认告警
@router.post("/alarms/{alarm_id}/acknowledge", summary="确认告警")
def acknowledge_alarm(
    alarm_id: str,
    request_body: AlarmAcknowledgeRequest | None = None,
    database_session: Session = Depends(get_database_session),
) -> dict:
    note = request_body.note if request_body is not None else None
    return alarm_service.acknowledge_alarm(database_session, alarm_id, note=note)


# 查询历史趋势与批次汇总
@router.get("/analytics/trends", summary="查询场景批次趋势")
def get_trends(
    scene_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    database_session: Session = Depends(get_database_session),
) -> dict:
    return analytics_service.get_trends(
        database_session, scene_id=scene_id, session_id=session_id, limit=limit
    )
