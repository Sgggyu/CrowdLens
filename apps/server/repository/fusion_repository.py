"""融合结果表数据访问。"""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from database.models import FusionResult


# 按主键查询融合结果
def find_fusion_result(session: Session, fusion_id: str) -> FusionResult | None:
    return session.get(FusionResult, fusion_id)


# 按批次、算法版本与配置摘要查询融合结果
def find_fusion_result_by_batch_config(
    session: Session,
    session_id: str,
    batch_id: str,
    algorithm_version: str,
    config_hash: str,
) -> FusionResult | None:
    statement = select(FusionResult).where(
        FusionResult.session_id == session_id,
        FusionResult.batch_id == batch_id,
        FusionResult.algorithm_version == algorithm_version,
        FusionResult.config_hash == config_hash,
    )
    return session.scalar(statement)


# 按条件分页查询融合结果
def list_fusion_results(
    session: Session,
    scene_id: str | None = None,
    session_id: str | None = None,
    batch_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[FusionResult], int]:
    statement = select(FusionResult)
    count_statement = select(func.count()).select_from(FusionResult)
    if scene_id:
        statement = statement.where(FusionResult.scene_id == scene_id)
        count_statement = count_statement.where(FusionResult.scene_id == scene_id)
    if session_id:
        statement = statement.where(FusionResult.session_id == session_id)
        count_statement = count_statement.where(FusionResult.session_id == session_id)
    if batch_id:
        statement = statement.where(FusionResult.batch_id == batch_id)
        count_statement = count_statement.where(FusionResult.batch_id == batch_id)

    total = int(session.scalar(count_statement) or 0)
    statement = (
        statement.order_by(FusionResult.created_at.desc(), FusionResult.fusion_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement).all()), total


# 查询批次最新一条融合结果
def find_latest_batch_fusion_result(
    session: Session, session_id: str, batch_id: str
) -> FusionResult | None:
    statement = (
        select(FusionResult)
        .where(
            FusionResult.session_id == session_id,
            FusionResult.batch_id == batch_id,
        )
        .order_by(FusionResult.created_at.desc(), FusionResult.fusion_id)
        .limit(1)
    )
    return session.scalar(statement)


# 删除会话下全部融合结果
def delete_fusion_results_by_session(session: Session, session_id: str) -> int:
    statement = (
        delete(FusionResult)
        .where(FusionResult.session_id == session_id)
        .execution_options(synchronize_session=False)
    )
    result = session.execute(statement)
    return int(result.rowcount or 0)
