"""批次融合任务、融合结果与实时事件接口。"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api.dependencies import (
    get_database_session,
    get_event_bus,
    get_fusion_service,
)
from service import fusion_service as fusion_service_module
from service.errors import create_not_found_error
from service.event_bus import EventBus
from service.fusion_service import FusionService

router = APIRouter(prefix="/api/v1", tags=["多视角融合"])


# 提交批次融合任务
@router.post(
    "/sessions/{session_id}/batches/{batch_id}/fusion",
    status_code=status.HTTP_202_ACCEPTED,
    summary="提交批次多视角融合任务",
)
def create_batch_fusion_task(
    session_id: str,
    batch_id: str,
    force: bool = Query(default=False, description="强制重新计算并保存新结果"),
    fusion_service: FusionService = Depends(get_fusion_service),
) -> dict:
    return fusion_service.submit_batch_fusion(session_id, batch_id, force=force)


# 查询融合任务状态
@router.get("/fusion/tasks/{task_id}", summary="查询融合任务状态")
def get_fusion_task(
    task_id: str,
    fusion_service: FusionService = Depends(get_fusion_service),
) -> dict:
    task = fusion_service.get_task(task_id)
    if task is None:
        raise create_not_found_error("融合任务", task_id)
    return task


# 查询融合结果列表
@router.get("/fusion/results", summary="查询融合结果列表")
def list_fusion_results(
    scene_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    database_session: Session = Depends(get_database_session),
) -> dict:
    return fusion_service_module.list_fusion_results(
        database_session,
        scene_id=scene_id,
        session_id=session_id,
        batch_id=batch_id,
        page=page,
        page_size=page_size,
    )


# 查询单个融合结果
@router.get("/fusion/results/{fusion_id}", summary="查询融合结果详情")
def get_fusion_result(
    fusion_id: str,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return fusion_service_module.get_fusion_result(database_session, fusion_id)


# 推送融合与告警实时事件流
@router.get("/events/stream", summary="订阅实时业务事件流")
async def stream_events(
    request: Request,
    event_bus: EventBus = Depends(get_event_bus),
):
    async def generate_events():
        queue = event_bus.subscribe()
        try:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                payload = json.dumps(event, ensure_ascii=False)
                yield f"event: {event.get('type', 'message')}\ndata: {payload}\n\n"
        finally:
            event_bus.unsubscribe(queue)

    return StreamingResponse(
        generate_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
