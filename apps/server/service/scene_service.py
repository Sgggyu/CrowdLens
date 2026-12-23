"""场景管理业务。"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models import Scene
from repository import scene_repository
from service.errors import (
    create_conflict_error,
    create_not_found_error,
)
from service.presenters import serialize_scene
from time_utils import get_utc_now


# 获取场景或抛出 404 异常
def require_scene(session: Session, scene_id: str) -> Scene:
    scene = scene_repository.find_scene(session, scene_id)
    if scene is None:
        raise create_not_found_error("场景", scene_id)
    return scene


# 将接口区域配置转换为数据库 JSON 结构
def normalize_regions(regions: list[dict] | None) -> list[dict] | None:
    if regions is None:
        return None
    normalized = []
    for region in regions:
        normalized.append(
            {
                "region_id": region["region_id"],
                "name": region.get("name", ""),
                "polygon": [[float(x_value), float(y_value)] for x_value, y_value in region["polygon"]],
            }
        )
    return normalized


# 列出全部场景
def list_scenes(session: Session) -> list[dict]:
    return [serialize_scene(scene) for scene in scene_repository.list_scenes(session)]


# 查询单个场景
def get_scene(session: Session, scene_id: str) -> dict:
    return serialize_scene(require_scene(session, scene_id))


# 创建场景
def create_scene(session: Session, payload: dict) -> dict:
    if scene_repository.find_scene(session, payload["scene_id"]) is not None:
        raise create_conflict_error(f"场景已存在: {payload['scene_id']}")
    scene = Scene(
        scene_id=payload["scene_id"],
        name=payload["name"],
        description=payload.get("description"),
        world_origin_x_m=payload.get("world_origin_x_m", 0.0),
        world_origin_y_m=payload.get("world_origin_y_m", 0.0),
        coordinate_unit="m",
        width_m=payload["width_m"],
        height_m=payload["height_m"],
        alarm_threshold=payload.get("alarm_threshold"),
        grid_resolution_m=payload.get("grid_resolution_m", 0.5),
        regions=normalize_regions(payload.get("regions", [])),
    )
    session.add(scene)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"创建场景冲突: {error.orig}") from error
    return serialize_scene(scene)


# 更新场景
def update_scene(session: Session, scene_id: str, updates: dict) -> dict:
    scene = require_scene(session, scene_id)
    allowed_fields = {
        "name",
        "description",
        "world_origin_x_m",
        "world_origin_y_m",
        "width_m",
        "height_m",
        "alarm_threshold",
        "grid_resolution_m",
        "regions",
    }
    for field, value in updates.items():
        if field not in allowed_fields:
            continue
        if field == "regions":
            value = normalize_regions(value)
        setattr(scene, field, value)
    scene.updated_at = get_utc_now()
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"更新场景冲突: {error.orig}") from error
    return serialize_scene(scene)


# 删除未被引用的场景
def delete_scene(session: Session, scene_id: str) -> dict:
    scene = require_scene(session, scene_id)
    camera_count, session_count = scene_repository.count_scene_references(session, scene_id)
    if camera_count or session_count:
        raise create_conflict_error(
            f"场景仍被 {camera_count} 个相机和 {session_count} 个会话引用，不能删除"
        )
    session.delete(scene)
    session.commit()
    return {"scene_id": scene_id, "deleted": True}
