"""历史趋势与批次回放查询业务。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from repository import (
    alarm_repository,
    batch_repository,
    detection_repository,
    fusion_repository,
    photo_repository,
    session_repository,
)
from service.errors import create_not_found_error
from service.presenters import format_optional_time
from service.scene_service import require_scene
from time_utils import format_utc_time


# 汇总场景或会话的批次趋势与融合结果
def get_trends(
    session: Session,
    scene_id: str | None = None,
    session_id: str | None = None,
    limit: int = 100,
) -> dict:
    # 解析需要统计的采集会话范围
    if scene_id:
        require_scene(session, scene_id)
    if session_id:
        capture_session = session_repository.find_session(session, session_id)
        if capture_session is None:
            raise create_not_found_error("采集会话", session_id)
        sessions = [capture_session]
    else:
        sessions = session_repository.list_sessions(session, scene_id)

    # 按会话与批次顺序汇总单图检测与融合结果
    items = []
    for capture_session in sessions:
        batches = batch_repository.list_batches(session, capture_session.session_id)
        expected_camera_ids = list(capture_session.expected_camera_ids or [])
        for capture_batch in batches:
            photos = photo_repository.list_batch_photos(
                session, capture_batch.session_id, capture_batch.batch_id
            )
            received_camera_ids = [photo.camera_id for photo in photos]
            batch_expected = list(
                capture_batch.expected_camera_ids
                if capture_batch.expected_camera_ids is not None
                else expected_camera_ids
            )
            camera_counts: dict[str, int | None] = {}
            captured_times = []
            for photo in photos:
                captured_times.append(photo.captured_at)
                detection = detection_repository.find_latest_detection_for_capture(
                    session, photo.capture_id
                )
                camera_counts[photo.camera_id] = (
                    int(detection.person_count) if detection is not None else None
                )
            fusion = fusion_repository.find_latest_batch_fusion_result(
                session, capture_batch.session_id, capture_batch.batch_id
            )
            alarm = (
                alarm_repository.find_alarm_by_fusion(session, fusion.fusion_id)
                if fusion is not None
                else None
            )
            captured_at = (
                format_utc_time(min(captured_times))
                if captured_times
                else format_optional_time(capture_batch.completed_at)
            )
            missing_camera_ids = [
                camera_id
                for camera_id in batch_expected
                if camera_id not in received_camera_ids
            ]
            items.append(
                {
                    "scene_id": capture_session.scene_id,
                    "session_id": capture_batch.session_id,
                    "batch_id": capture_batch.batch_id,
                    "sequence": capture_batch.sequence,
                    "status": capture_batch.status,
                    "expected_camera_ids": batch_expected,
                    "received_camera_ids": received_camera_ids,
                    "missing_camera_ids": missing_camera_ids,
                    "complete": len(missing_camera_ids) == 0 and len(batch_expected) > 0,
                    "captured_at": captured_at,
                    "camera_counts": camera_counts,
                    "fused_person_count": (
                        int(fusion.person_count) if fusion is not None else None
                    ),
                    "fusion_id": fusion.fusion_id if fusion is not None else None,
                    "region_stats": fusion.region_stats if fusion is not None else [],
                    "alarm_id": alarm.alarm_id if alarm is not None else None,
                    "alarm_status": alarm.status if alarm is not None else None,
                }
            )

    # 取最近 limit 个批次并按时间正序返回趋势序列
    items = items[-limit:] if limit > 0 else []
    fused_items = [item for item in items if item["fused_person_count"] is not None]
    return {
        "items": items,
        "summary": {
            "batch_count": len(items),
            "fused_batch_count": len(fused_items),
            "alarm_count": sum(1 for item in items if item["alarm_id"] is not None),
            "latest_fused_person_count": (
                fused_items[-1]["fused_person_count"] if fused_items else None
            ),
        },
    }
