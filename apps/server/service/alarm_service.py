"""告警查询与确认业务。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from repository import alarm_repository
from service.errors import create_conflict_error, create_not_found_error
from service.presenters import serialize_alarm
from time_utils import get_utc_now


# 获取告警记录或抛出 404 异常
def require_alarm(session: Session, alarm_id: str):
    alarm = alarm_repository.find_alarm(session, alarm_id)
    if alarm is None:
        raise create_not_found_error("告警", alarm_id)
    return alarm


# 按条件分页查询告警列表及状态汇总
def list_alarms(
    session: Session,
    scene_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    fusion_id: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    rows, total = alarm_repository.list_alarms(
        session,
        scene_id=scene_id,
        session_id=session_id,
        batch_id=batch_id,
        fusion_id=fusion_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [serialize_alarm(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "status_counts": alarm_repository.count_alarms_by_status(session, scene_id),
    }


# 查询单个告警
def get_alarm(session: Session, alarm_id: str) -> dict:
    return serialize_alarm(require_alarm(session, alarm_id))


# 确认告警并记录确认说明
def acknowledge_alarm(session: Session, alarm_id: str, note: str | None = None) -> dict:
    alarm = require_alarm(session, alarm_id)
    if alarm.status == "acknowledged":
        raise create_conflict_error(f"告警已确认: {alarm_id}")
    alarm.status = "acknowledged"
    alarm.acknowledged_at = get_utc_now()
    alarm.acknowledge_note = note
    session.commit()
    return serialize_alarm(alarm)
