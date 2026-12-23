"""进程内异步任务队列与任务状态管理。"""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from service.errors import ServiceError
from time_utils import format_utc_time, get_utc_now


# 管理融合等后台任务串行执行与状态查询
class TaskQueue:
    def __init__(self, max_workers: int = 1) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="crowdlens-task"
        )
        self._tasks: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    # 提交后台任务，相同去重键的运行中任务直接复用
    def submit_task(
        self,
        task_type: str,
        dedupe_key: str | None,
        task_callable: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        with self._lock:
            if dedupe_key:
                for record in self._tasks.values():
                    if (
                        record["dedupe_key"] == dedupe_key
                        and record["status"] in ("pending", "running")
                    ):
                        return dict(record)
            task_id = str(uuid.uuid4())
            record = {
                "task_id": task_id,
                "task_type": task_type,
                "dedupe_key": dedupe_key,
                "status": "pending",
                "result": None,
                "error": None,
                "created_at": format_utc_time(get_utc_now()),
                "started_at": None,
                "finished_at": None,
            }
            self._tasks[task_id] = record
        self._executor.submit(self._run_task, task_id, task_callable)
        return dict(record)

    # 执行任务并记录成功或失败状态
    def _run_task(self, task_id: str, task_callable: Callable[[], dict[str, Any]]) -> None:
        self._update_task(task_id, status="running", started_at=format_utc_time(get_utc_now()))
        try:
            result = task_callable()
        except ServiceError as error:
            self._update_task(
                task_id,
                status="failed",
                error={"code": error.code, "detail": error.message},
                finished_at=format_utc_time(get_utc_now()),
            )
            return
        except Exception as error:  # noqa: BLE001
            self._update_task(
                task_id,
                status="failed",
                error={"code": "task_failed", "detail": str(error)},
                finished_at=format_utc_time(get_utc_now()),
            )
            return
        self._update_task(
            task_id,
            status="succeeded",
            result=result,
            finished_at=format_utc_time(get_utc_now()),
        )

    # 更新任务状态字段
    def _update_task(self, task_id: str, **fields: Any) -> None:
        with self._lock:
            record = self._tasks.get(task_id)
            if record is not None:
                record.update(fields)

    # 查询任务状态
    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._tasks.get(task_id)
            return dict(record) if record is not None else None

    # 关闭任务线程池
    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
