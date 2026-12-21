"""服务状态接口。"""

from __future__ import annotations

import resource
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.dependencies import get_database_session, get_object_storage
from storage.base import ObjectStorage

router = APIRouter(prefix="/api/v1", tags=["服务状态"])


# 读取当前 Server 进程常驻内存（MB）
def read_process_rss_mb() -> float | None:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024.0, 2)
    except OSError:
        return None
    return None


# 返回数据库、对象存储与进程内存状态
@router.get("/health", summary="服务健康检查")
def get_health(
    database_session: Session = Depends(get_database_session),
    storage: ObjectStorage = Depends(get_object_storage),
) -> dict:
    database_session.execute(text("SELECT 1"))
    peak_rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)
    return {
        "status": "ok",
        "database": "ok",
        "storage_bucket": storage.bucket,
        "process_rss_mb": read_process_rss_mb(),
        "process_peak_rss_mb": peak_rss_mb,
    }
