"""UTC 时间的格式化与解析。"""

from __future__ import annotations

from datetime import datetime, timezone

ISO_UTC_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


# 获取当前带时区的 UTC 时间
def get_utc_now() -> datetime:
    return datetime.now(timezone.utc)


# 将带时区时间格式化为毫秒精度 UTC 字符串
def format_utc_time(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("UTC timestamp must include timezone information")
    normalized = value.astimezone(timezone.utc)
    milliseconds = normalized.microsecond // 1000
    return normalized.strftime("%Y-%m-%dT%H:%M:%S.") + f"{milliseconds:03d}Z"


# 解析 CapturePacket V1 使用的 UTC ISO-8601 字符串
def parse_utc_time(value: str) -> datetime:
    try:
        parsed = datetime.strptime(value, ISO_UTC_FORMAT)
    except ValueError as error:
        raise ValueError(f"Invalid UTC timestamp: {value}") from error
    return parsed.replace(tzinfo=timezone.utc)
