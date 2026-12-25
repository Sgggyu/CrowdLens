"""单图检测结果表数据访问。"""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from database.models import DetectionResult, Photo


# 按 capture_id、模型版本与配置摘要查询检测结果
def find_detection(
    session: Session,
    capture_id: str,
    model_version: str,
    config_hash: str,
) -> DetectionResult | None:
    statement = select(DetectionResult).where(
        DetectionResult.capture_id == capture_id,
        DetectionResult.model_version == model_version,
        DetectionResult.config_hash == config_hash,
    )
    return session.scalar(statement)


# 查询单张图片的全部检测结果
def list_detections_for_capture(
    session: Session,
    capture_id: str,
    model_version: str | None = None,
    config_hash: str | None = None,
) -> list[DetectionResult]:
    statement = select(DetectionResult).where(
        DetectionResult.capture_id == capture_id
    )
    if model_version:
        statement = statement.where(DetectionResult.model_version == model_version)
    if config_hash:
        statement = statement.where(DetectionResult.config_hash == config_hash)
    statement = statement.order_by(DetectionResult.created_at, DetectionResult.detection_id)
    return list(session.scalars(statement).all())


# 查询单张图片最新一条检测结果
def find_latest_detection_for_capture(
    session: Session, capture_id: str
) -> DetectionResult | None:
    statement = (
        select(DetectionResult)
        .where(DetectionResult.capture_id == capture_id)
        .order_by(DetectionResult.created_at.desc(), DetectionResult.detection_id)
        .limit(1)
    )
    return session.scalar(statement)


# 按模型版本、配置及批次条件分页查询检测结果
def list_detections(
    session: Session,
    capture_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    model_version: str | None = None,
    config_hash: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[DetectionResult], int]:
    statement = select(DetectionResult)
    count_statement = select(func.count()).select_from(DetectionResult)

    # 按会话或批次过滤时需要关联图片表
    if session_id or batch_id:
        join_condition = DetectionResult.capture_id == Photo.capture_id
        statement = statement.join(Photo, join_condition)
        count_statement = count_statement.join(Photo, join_condition)
    if capture_id:
        statement = statement.where(DetectionResult.capture_id == capture_id)
        count_statement = count_statement.where(DetectionResult.capture_id == capture_id)
    if session_id:
        statement = statement.where(Photo.session_id == session_id)
        count_statement = count_statement.where(Photo.session_id == session_id)
    if batch_id:
        statement = statement.where(Photo.batch_id == batch_id)
        count_statement = count_statement.where(Photo.batch_id == batch_id)
    if model_version:
        statement = statement.where(DetectionResult.model_version == model_version)
        count_statement = count_statement.where(
            DetectionResult.model_version == model_version
        )
    if config_hash:
        statement = statement.where(DetectionResult.config_hash == config_hash)
        count_statement = count_statement.where(DetectionResult.config_hash == config_hash)

    total = int(session.scalar(count_statement) or 0)
    statement = (
        statement.order_by(DetectionResult.created_at.desc(), DetectionResult.detection_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement).all()), total


# 删除会话下全部图片的检测结果
def delete_detections_by_photo_session(session: Session, session_id: str) -> int:
    capture_ids = select(Photo.capture_id).where(Photo.session_id == session_id)
    statement = (
        delete(DetectionResult)
        .where(DetectionResult.capture_id.in_(capture_ids))
        .execution_options(synchronize_session=False)
    )
    result = session.execute(statement)
    return int(result.rowcount or 0)
