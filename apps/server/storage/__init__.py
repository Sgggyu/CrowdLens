"""对象存储模块。"""

from __future__ import annotations

from storage.base import ObjectStorage, ObjectStorageError
from storage.minio_storage import MinioObjectStorage

__all__ = ["MinioObjectStorage", "ObjectStorage", "ObjectStorageError"]
