"""Storage abstraction supporting local filesystem and S3-compatible object storage (Phase 6)."""

from __future__ import annotations

import os
import shutil
from abc import ABC, abstractmethod
from typing import Any, BinaryIO, List, Optional

from app.core.config import settings


class StorageError(RuntimeError):
    """Raised when a storage backend operation fails."""


class StorageBackend(ABC):
    """Abstract storage interface so local disk can be swapped for S3."""

    @abstractmethod
    def save_file(self, src_path: str, key: str) -> str:
        """Persist a local file at ``key`` and return the stored path/URI."""

    @abstractmethod
    def save_stream(self, stream: BinaryIO, key: str) -> str:
        """Persist a binary stream at ``key`` and return the stored path/URI."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if ``key`` exists in storage."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete ``key`` from storage; return True if deleted."""

    @abstractmethod
    def get_url(self, key: str) -> str:
        """Return a retrievable URL or path for ``key``."""

    @abstractmethod
    def list_keys(self, prefix: str = "") -> List[str]:
        """List stored keys matching ``prefix``."""


class LocalStorageBackend(StorageBackend):
    """Stores artifacts on local disk under ``base_dir``."""

    def __init__(self, base_dir: Optional[str] = None) -> None:
        self.base_dir = os.path.abspath(base_dir or settings.storage_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def _resolve(self, key: str) -> str:
        clean = key.lstrip("/\\").replace("..", "")
        full = os.path.abspath(os.path.join(self.base_dir, clean))
        if not full.startswith(self.base_dir):
            raise StorageError(f"Invalid storage key path: {key}")
        return full

    def save_file(self, src_path: str, key: str) -> str:
        if not os.path.exists(src_path):
            raise StorageError(f"Source file does not exist: {src_path}")
        dest = self._resolve(key)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src_path, dest)
        return dest

    def save_stream(self, stream: BinaryIO, key: str) -> str:
        dest = self._resolve(key)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as out:
            shutil.copyfileobj(stream, out)
        return dest

    def exists(self, key: str) -> bool:
        return os.path.exists(self._resolve(key))

    def delete(self, key: str) -> bool:
        target = self._resolve(key)
        if os.path.exists(target):
            os.remove(target)
            return True
        return False

    def get_url(self, key: str) -> str:
        clean = key.lstrip("/\\").replace("\\", "/")
        return f"/storage/{clean}"

    def list_keys(self, prefix: str = "") -> List[str]:
        root = self._resolve(prefix) if prefix else self.base_dir
        if not os.path.exists(root):
            return []
        keys: List[str] = []
        for dirpath, _, filenames in os.walk(root):
            for fname in filenames:
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, self.base_dir).replace("\\", "/")
                keys.append(rel)
        return sorted(keys)


class S3StorageBackend(StorageBackend):
    """S3-compatible storage backend (AWS S3 / MinIO / Cloudflare R2)."""

    def __init__(
        self,
        bucket: Optional[str] = None,
        region: Optional[str] = None,
        endpoint_url: Optional[str] = None,
        access_key_id: Optional[str] = None,
        secret_access_key: Optional[str] = None,
        client: Optional[Any] = None,
    ) -> None:
        self.bucket = bucket or settings.s3_bucket
        self.region = region or settings.s3_region
        self.endpoint_url = endpoint_url or settings.s3_endpoint_url or None
        if not self.bucket:
            raise StorageError("S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        if client is not None:
            self._client = client
        else:
            import boto3  # type: ignore[import-not-found]

            self._client = boto3.client(
                "s3",
                region_name=self.region,
                endpoint_url=self.endpoint_url,
                aws_access_key_id=access_key_id or settings.s3_access_key_id or None,
                aws_secret_access_key=secret_access_key or settings.s3_secret_access_key or None,
            )

    @staticmethod
    def _norm_key(key: str) -> str:
        return key.lstrip("/").replace("\\", "/")

    def save_file(self, src_path: str, key: str) -> str:
        if not os.path.exists(src_path):
            raise StorageError(f"Source file does not exist: {src_path}")
        k = self._norm_key(key)
        self._client.upload_file(src_path, self.bucket, k)
        return f"s3://{self.bucket}/{k}"

    def save_stream(self, stream: BinaryIO, key: str) -> str:
        k = self._norm_key(key)
        self._client.upload_fileobj(stream, self.bucket, k)
        return f"s3://{self.bucket}/{k}"

    def exists(self, key: str) -> bool:
        k = self._norm_key(key)
        try:
            self._client.head_object(Bucket=self.bucket, Key=k)
            return True
        except Exception:
            return False

    def delete(self, key: str) -> bool:
        k = self._norm_key(key)
        self._client.delete_object(Bucket=self.bucket, Key=k)
        return True

    def get_url(self, key: str) -> str:
        k = self._norm_key(key)
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": k},
            ExpiresIn=3600,
        )

    def list_keys(self, prefix: str = "") -> List[str]:
        resp = self._client.list_objects_v2(Bucket=self.bucket, Prefix=self._norm_key(prefix))
        return [obj["Key"] for obj in resp.get("Contents", [])]


def get_storage_backend() -> StorageBackend:
    """Factory returning the configured storage backend (local or s3)."""
    if settings.storage_backend.lower() == "s3":
        return S3StorageBackend()
    return LocalStorageBackend()
