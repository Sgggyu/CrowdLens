"""同步批次与完整性查询业务。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from database.models import CaptureBatch
from repository import batch_repository, photo_repository
from service.errors import create_not_found_error
from service.presenters import serialize_batch, serialize_photo
from service.session_service import require_session


# 计算批次有效预期视角与已接收视角
def resolve_batch_cameras(
    session: Session, capture_batch: CaptureBatch
) -> tuple[list[str], list[str]]:
    capture_session = require_session(session, capture_batch.session_id)
    expected_camera_ids = list(
        capture_batch.expected_camera_ids
        if capture_batch.expected_camera_ids is not None
        else capture_session.expected_camera_ids or []
    )
    batch_photos = photo_repository.list_batch_photos(
        session, capture_batch.session_id, capture_batch.batch_id
    )
    received_camera_ids = [photo.camera_id for photo in batch_photos]
    return expected_camera_ids, received_camera_ids


# 列出会话下全部同步批次及完整性
def list_batches(session: Session, session_id: str) -> list[dict]:
    require_session(session, session_id)
    batches = batch_repository.list_batches(session, session_id)
    result_items: list[dict] = []
    for capture_batch in batches:
        expected_camera_ids, received_camera_ids = resolve_batch_cameras(session, capture_batch)
        result_items.append(
            serialize_batch(capture_batch, expected_camera_ids, received_camera_ids)
        )
    return result_items


# 查询单个批次详情、图片列表与缺失视角
def get_batch(session: Session, session_id: str, batch_id: str) -> dict:
    require_session(session, session_id)
    capture_batch = batch_repository.find_batch(session, session_id, batch_id)
    if capture_batch is None:
        raise create_not_found_error("同步批次", f"{session_id}/{batch_id}")
    expected_camera_ids, received_camera_ids = resolve_batch_cameras(session, capture_batch)
    batch_payload = serialize_batch(
        capture_batch, expected_camera_ids, received_camera_ids
    )
    photos = photo_repository.list_batch_photos(session, session_id, batch_id)
    batch_payload["photos"] = [serialize_photo(photo) for photo in photos]
    return batch_payload
