"""采集会话管理业务。"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models import CaptureSession
from repository import session_repository
from service.camera_service import require_camera
from service.errors import (
    create_bad_request_error,
    create_conflict_error,
    create_not_found_error,
)
from service.presenters import serialize_session
from service.scene_service import require_scene
from time_utils import get_utc_now


# 获取会话或抛出 404 异常
def require_session(session: Session, session_id: str) -> CaptureSession:
    capture_session = session_repository.find_session(session, session_id)
    if capture_session is None:
        raise create_not_found_error("采集会话", session_id)
    return capture_session


# 校验预期相机列表均属于指定场景
def validate_expected_cameras(
    session: Session, scene_id: str, camera_ids: list[str]
) -> list[str]:
    if not camera_ids:
        raise create_bad_request_error("expected_camera_ids 不能为空")
    unique_camera_ids: list[str] = []
    for camera_id in camera_ids:
        camera = require_camera(session, camera_id)
        if camera.scene_id != scene_id:
            raise create_bad_request_error(
                f"相机 {camera_id} 不属于场景 {scene_id}"
            )
        if camera_id not in unique_camera_ids:
            unique_camera_ids.append(camera_id)
    return unique_camera_ids


# 列出采集会话
def list_sessions(session: Session, scene_id: str | None = None) -> list[dict]:
    if scene_id:
        require_scene(session, scene_id)
    sessions = session_repository.list_sessions(session, scene_id)
    return [serialize_session(capture_session) for capture_session in sessions]


# 查询单个采集会话
def get_session(session: Session, session_id: str) -> dict:
    return serialize_session(require_session(session, session_id))


# 创建采集会话
def create_session(session: Session, payload: dict) -> dict:
    require_scene(session, payload["scene_id"])
    if session_repository.find_session(session, payload["session_id"]) is not None:
        raise create_conflict_error(f"采集会话已存在: {payload['session_id']}")
    expected_camera_ids = validate_expected_cameras(
        session, payload["scene_id"], payload["expected_camera_ids"]
    )
    status = payload.get("status", "active")
    now = get_utc_now()
    capture_session = CaptureSession(
        session_id=payload["session_id"],
        scene_id=payload["scene_id"],
        name=payload["name"],
        source=payload["source"],
        expected_camera_ids=expected_camera_ids,
        capture_interval_ms=payload.get("capture_interval_ms"),
        status=status,
        started_at=payload.get("started_at") or (now if status == "active" else None),
        ended_at=payload.get("ended_at") or (now if status == "ended" else None),
    )
    session.add(capture_session)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"创建采集会话冲突: {error.orig}") from error
    return serialize_session(capture_session)


# 更新采集会话配置与生命周期状态
def update_session(session: Session, session_id: str, updates: dict) -> dict:
    capture_session = require_session(session, session_id)
    if "expected_camera_ids" in updates:
        capture_session.expected_camera_ids = validate_expected_cameras(
            session, capture_session.scene_id, updates["expected_camera_ids"]
        )
    for field in ("name", "capture_interval_ms"):
        if field in updates:
            setattr(capture_session, field, updates[field])
    if "status" in updates:
        status = updates["status"]
        capture_session.status = status
        if status == "ended":
            capture_session.ended_at = get_utc_now()
        else:
            capture_session.ended_at = None
            if capture_session.started_at is None:
                capture_session.started_at = get_utc_now()
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error(f"更新采集会话冲突: {error.orig}") from error
    return serialize_session(capture_session)


# 删除尚未产生批次的采集会话
def delete_session(session: Session, session_id: str) -> dict:
    capture_session = require_session(session, session_id)
    if session_repository.session_has_batches(session, session_id):
        raise create_conflict_error("采集会话已存在同步批次，不能删除")
    session.delete(capture_session)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise create_conflict_error("采集会话仍被其他业务数据引用，不能删除") from error
    return {"session_id": session_id, "deleted": True}
