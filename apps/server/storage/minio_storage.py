"""MinIO 原图对象存储实现。"""

from __future__ import annotations

from datetime import timedelta
from typing import BinaryIO, Iterator

from minio import Minio
from minio.error import S3Error

from config import MinioConfig
from storage.base import ObjectStorageError


# 保证对象路径不包含非法标识符或路径穿越片段
def validate_object_key(object_key: str) -> None:
    parts = object_key.split("/")
    if not object_key or object_key.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Invalid object key: {object_key}")


# 使用 MinIO 客户端保存和读取原图对象
class MinioObjectStorage:
    def __init__(self, config: MinioConfig) -> None:
        self.config = config
        self.bucket = config.bucket
        self.client = Minio(
            config.endpoint,
            access_key=config.access_key,
            secret_key=config.secret_key,
            secure=config.secure,
        )

    # 确保目标 Bucket 存在，不存在时创建
    def ensure_bucket(self) -> None:
        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
        except (S3Error, Exception) as error:
            raise ObjectStorageError(f"无法连接或初始化 MinIO Bucket: {error}") from error

    # 上传原始 JPEG 文件对象
    def put_file(
        self,
        object_key: str,
        file_object: BinaryIO,
        length: int,
        content_type: str = "image/jpeg",
    ) -> None:
        validate_object_key(object_key)
        try:
            file_object.seek(0)
            self.client.put_object(
                self.bucket,
                object_key,
                file_object,
                length=length,
                content_type=content_type,
            )
        except (S3Error, Exception) as error:
            raise ObjectStorageError(f"写入 MinIO 对象失败: {error}") from error

    # 按块读取对象内容，并保证响应连接被关闭
    def get_object_chunks(self, object_key: str) -> Iterator[bytes]:
        validate_object_key(object_key)
        try:
            response = self.client.get_object(self.bucket, object_key)
        except (S3Error, Exception) as error:
            raise ObjectStorageError(f"读取 MinIO 对象失败: {error}") from error
        try:
            for chunk in response.stream(64 * 1024):
                yield chunk
        finally:
            response.close()
            response.release_conn()

    # 判断指定对象是否存在
    def object_exists(self, object_key: str) -> bool:
        validate_object_key(object_key)
        try:
            self.client.stat_object(self.bucket, object_key)
            return True
        except S3Error as error:
            if error.code in {"NoSuchKey", "NoSuchObject"}:
                return False
            raise ObjectStorageError(f"查询 MinIO 对象失败: {error}") from error
        except Exception as error:
            raise ObjectStorageError(f"查询 MinIO 对象失败: {error}") from error

    # 删除指定对象
    def delete_object(self, object_key: str) -> None:
        validate_object_key(object_key)
        try:
            self.client.remove_object(self.bucket, object_key)
        except (S3Error, Exception) as error:
            raise ObjectStorageError(f"删除 MinIO 对象失败: {error}") from error

    # 生成带有效期的预签名访问地址
    def create_presigned_url(self, object_key: str, expires_seconds: int) -> str:
        validate_object_key(object_key)
        try:
            return self.client.presigned_get_object(
                self.bucket,
                object_key,
                expires=timedelta(seconds=expires_seconds),
            )
        except (S3Error, Exception) as error:
            raise ObjectStorageError(f"生成预签名地址失败: {error}") from error

    # 关闭底层 HTTP 连接池
    def close(self) -> None:
        http_client = getattr(self.client, "_http", None)
        if http_client is not None and hasattr(http_client, "clear"):
            http_client.clear()
