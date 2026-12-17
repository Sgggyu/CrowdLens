"""UTC 时间格式工具。"""

from __future__ import annotations

from datetime import datetime, timezone


# 获取当前 UTC 时间字符串
def get_iso_time() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
