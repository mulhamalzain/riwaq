"""File storage (PRD 7, 14): S3-compatible object store in Compose (SeaweedFS), memory in tests.
Every key the app writes starts with t/{tenant_id}/ (callers build it with tenant_key)."""

from __future__ import annotations

import asyncio
import io
import uuid
from typing import Protocol
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error


def tenant_key(tenant_id: uuid.UUID, path: str) -> str:
    return f"t/{tenant_id}/{path}"


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes | None: ...
    async def delete(self, key: str) -> None: ...


class MemoryStorage:
    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self._data[key] = data

    async def get(self, key: str) -> bytes | None:
        return self._data.get(key)

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)


class S3Storage:
    """minio client (blocking) run in a worker thread so the event loop never waits on it."""

    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str) -> None:
        url = urlparse(endpoint)
        self._bucket = bucket
        self._client = Minio(
            url.netloc,
            access_key=access_key,
            secret_key=secret_key,
            secure=url.scheme == "https",
        )
        self._ready = False

    def _ensure_bucket(self) -> None:
        if not self._ready:
            if not self._client.bucket_exists(self._bucket):
                self._client.make_bucket(self._bucket)
            self._ready = True

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        def _put() -> None:
            self._ensure_bucket()
            self._client.put_object(
                self._bucket, key, io.BytesIO(data), len(data), content_type=content_type
            )

        await asyncio.to_thread(_put)

    async def get(self, key: str) -> bytes | None:
        def _get() -> bytes | None:
            self._ensure_bucket()
            try:
                res = self._client.get_object(self._bucket, key)
            except S3Error as exc:
                if exc.code in {"NoSuchKey", "NoSuchObject"}:
                    return None
                raise
            try:
                return res.read()
            finally:
                res.close()
                res.release_conn()

        return await asyncio.to_thread(_get)

    async def delete(self, key: str) -> None:
        def _delete() -> None:
            self._ensure_bucket()
            self._client.remove_object(self._bucket, key)

        await asyncio.to_thread(_delete)
