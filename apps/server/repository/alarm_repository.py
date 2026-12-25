"""告警表数据访问。"""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from database.models import Alarm


# 按主键查询告警
def find_alarm(session: Session, alarm_id: str) -> Alarm | None:
    return session.get(Alarm, alarm_id)


# 按融合结果查询告警
def find_alarm_by_fusion(session: Session, fusion_id: str) -> Alarm | None:
    statement = select(Alarm).where(Alarm.fusion_id == fusion_id)
    return session.scalar(statement)


# 按条件分页查询告警
def list_alarms(
    session: Session,
    scene_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    fusion_id: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Alarm], int]:
    statement = select(Alarm)
    count_statement = select(func.count()).select_from(Alarm)
    filters = {
        Alarm.scene_id: scene_id,
        Alarm.session_id: session_id,
        Alarm.batch_id: batch_id,
        Alarm.fusion_id: fusion_id,
        Alarm.status: status,
    }
    for column, value in filters.items():
        if value:
            statement = statement.where(column == value)
            count_statement = count_statement.where(column == value)

    total = int(session.scalar(count_statement) or 0)
    statement = (
        statement.order_by(Alarm.created_at.desc(), Alarm.alarm_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement).all()), total


# 统计告警状态数量
def count_alarms_by_status(session: Session, scene_id: str | None = None) -> dict[str, int]:
    statement = select(Alarm.status, func.count()).group_by(Alarm.status)
    if scene_id:
        statement = statement.where(Alarm.scene_id == scene_id)
    counts = {"active": 0, "acknowledged": 0}
    for status, count in session.execute(statement).all():
        counts[str(status)] = int(count)
    return counts


# 删除会话下全部告警记录
def delete_alarms_by_session(session: Session, session_id: str) -> int:
    statement = (
        delete(Alarm)
        .where(Alarm.session_id == session_id)
        .execution_options(synchronize_session=False)
    )
    result = session.execute(statement)
    return int(result.rowcount or 0)
