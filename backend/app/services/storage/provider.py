"""Storage provider abstraction for local development and private AWS S3."""

from abc import ABC, abstractmethod
import hashlib
import hmac
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlencode

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings


class StorageError(Exception):
    """Raised when saving, retrieving, or signing stored files fails."""


class StorageProvider(ABC):
    """Abstract storage backend for candidate resumes and tailored documents."""

    backend_name: str

    @abstractmethod
    def save_bytes(self, storage_key: str, content: bytes, content_type: str = "application/pdf") -> str:
        """Persist file bytes under storage_key and return the canonical key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Read and return raw bytes for storage_key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete stored file if it exists."""

    @abstractmethod
    def create_signed_url(self, storage_key: str, expires_in_seconds: int = 300) -> str:
        """Return a time-limited signed URL for secure file preview/download."""


class LocalStorageProvider(StorageProvider):
    """Filesystem storage adapter for local development with HMAC-signed preview URLs."""

    backend_name = "local"

    def __init__(self, base_path: str, signing_secret: str, download_endpoint_path: str = "/api/v1/candidate/resumes/local-download") -> None:
        self.base_dir = Path(base_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.signing_secret = signing_secret
        self.download_endpoint_path = download_endpoint_path

    def _resolve_safe_path(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/\\")
        if not clean_key or ".." in Path(clean_key).parts:
            raise StorageError("Invalid storage key.")
        target = (self.base_dir / clean_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise StorageError("Storage key resolves outside configured root directory.")
        return target

    def save_bytes(self, storage_key: str, content: bytes, content_type: str = "application/pdf") -> str:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return storage_key.lstrip("/\\")

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise StorageError("Stored file not found.")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.is_file():
            target.unlink()

    def _sign_token(self, storage_key: str, expires_at: int) -> str:
        message = f"{storage_key}:{expires_at}".encode("utf-8")
        return hmac.new(self.signing_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()

    def create_signed_url(self, storage_key: str, expires_in_seconds: int = 300) -> str:
        expires_at = int(time.time()) + expires_in_seconds
        sig = self._sign_token(storage_key, expires_at)
        query = urlencode({"key": storage_key, "expires": expires_at, "sig": sig})
        return f"{self.download_endpoint_path}?{query}"

    def verify_signed_params(self, storage_key: str, expires: int, sig: str) -> bool:
        """Verify HMAC signature and expiration timestamp in constant time."""
        if expires < int(time.time()):
            return False
        expected = self._sign_token(storage_key, expires)
        return hmac.compare_digest(expected, sig)


class S3StorageProvider(StorageProvider):
    """Private AWS S3 storage adapter with AES256 encryption and presigned URLs."""

    backend_name = "s3"

    def __init__(
        self,
        bucket: str,
        region: str,
        access_key_id: str = "",
        secret_access_key: str = "",
        s3_client: Any | None = None,
    ) -> None:
        if not bucket:
            raise StorageError("AWS_S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        self.bucket = bucket
        if s3_client is not None:
            self.client = s3_client
        else:
            kwargs: dict[str, Any] = {"region_name": region}
            if access_key_id and secret_access_key:
                kwargs["aws_access_key_id"] = access_key_id
                kwargs["aws_secret_access_key"] = secret_access_key
            self.client = boto3.client("s3", **kwargs)

    def save_bytes(self, storage_key: str, content: bytes, content_type: str = "application/pdf") -> str:
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=storage_key,
                Body=content,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Failed to upload document to S3.") from exc
        return storage_key

    def read_bytes(self, storage_key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=storage_key)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Failed to read document from S3.") from exc

    def delete(self, storage_key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=storage_key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Failed to delete document from S3.") from exc

    def create_signed_url(self, storage_key: str, expires_in_seconds: int = 300) -> str:
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": storage_key},
                ExpiresIn=expires_in_seconds,
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Failed to generate S3 presigned URL.") from exc


def get_storage_provider(settings: Settings) -> StorageProvider:
    """Instantiate the configured storage backend."""
    if settings.storage_backend == "s3":
        return S3StorageProvider(
            bucket=settings.aws_s3_bucket,
            region=settings.aws_region,
            access_key_id=settings.aws_access_key_id,
            secret_access_key=settings.aws_secret_access_key,
        )
    return LocalStorageProvider(
        base_path=settings.local_storage_path,
        signing_secret=settings.app_secret_key,
    )
