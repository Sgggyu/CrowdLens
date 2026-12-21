"""场景管理接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.dependencies import get_database_session
from api.schemas.scene_schemas import (
    SceneCreateRequest,
    SceneUpdateRequest,
)
from service import scene_service

router = APIRouter(prefix="/api/v1/scenes", tags=["场景管理"])


# 查询全部场景
@router.get("", summary="列出全部场景")
def list_scenes(database_session: Session = Depends(get_database_session)) -> list[dict]:
    return scene_service.list_scenes(database_session)


# 创建场景
@router.post("", status_code=201, summary="创建场景")
def create_scene(
    request_body: SceneCreateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return scene_service.create_scene(database_session, request_body.model_dump())


# 查询单个场景
@router.get("/{scene_id}", summary="查询场景详情")
def get_scene(
    scene_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return scene_service.get_scene(database_session, scene_id)


# 更新场景
@router.patch("/{scene_id}", summary="更新场景")
def update_scene(
    scene_id: str,
    request_body: SceneUpdateRequest,
    database_session: Session = Depends(get_database_session),
) -> dict:
    return scene_service.update_scene(
        database_session, scene_id, request_body.model_dump(exclude_unset=True)
    )


# 删除场景
@router.delete("/{scene_id}", summary="删除场景")
def delete_scene(
    scene_id: str, database_session: Session = Depends(get_database_session)
) -> dict:
    return scene_service.delete_scene(database_session, scene_id)
