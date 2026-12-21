"""业务异常定义与快捷构造。"""

from __future__ import annotations


# 携带 HTTP 状态码与业务错误码的服务异常
class ServiceError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


# 构造资源不存在异常
def create_not_found_error(entity: str, identifier: str) -> ServiceError:
    return ServiceError(404, "not_found", f"{entity} 不存在: {identifier}")


# 构造业务冲突异常
def create_conflict_error(message: str, code: str = "conflict") -> ServiceError:
    return ServiceError(409, code, message)


# 构造请求参数错误异常
def create_bad_request_error(message: str, code: str = "bad_request") -> ServiceError:
    return ServiceError(422, code, message)
