"""SQLite 使用的 UTC 毫秒时间列类型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

from crowdlens_server.time_utils import format_utc_time, parse_utc_time


# 将带时区的 UTC 时间保存为毫秒精度 ISO-8601 文本
class UTCDateTime(TypeDecorator):
    impl = String(24)
    cache_ok = True

    # 写入前格式化 UTC 时间
    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise ValueError("UTCDateTime requires a datetime value")
        return format_utc_time(value)

    # 读取后还原带时区的 UTC 时间
    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return parse_utc_time(value)
