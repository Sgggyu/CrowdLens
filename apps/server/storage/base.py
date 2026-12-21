"""对象存储访问接口与异常定义。"""

from __future__ import annotations

from typing import BinaryIO, Iterator, Protocol


# 对象存储操作失败异常
class ObjectStorageError(Exception):
    pass


# 定义原图对象存储访问接口
class ObjectStorage(Protocol):
    bucket: str

    # 确保目标 Bucket 存在
    def ensure_bucket(self) -> None: ...

    # 上传文件对象并返回对象大小
    def put_file(
        self,
        object_key: str,
        file_object: BinaryIO,
        length: int,
        content_type: str = "image/jpeg",
    ) -> None: ...

    # 按块读取对象内容并在结束后释放连接
    def get_object_chunks(self, object_key: str) -> Iterator[bytes]: ...

    # 判断对象是否存在
    def object_exists(self, object_key: str) -> bool: ...

    # 删除指定对象
    def delete_object(self, object_key: str) -> None: ...

    # 生成带有效期的预签名访问地址
    def create_presigned_url(self, object_key: str, expires_seconds: int) -> str: ...

    # 关闭客户端连接资源
    def close(self) -> None: ...
