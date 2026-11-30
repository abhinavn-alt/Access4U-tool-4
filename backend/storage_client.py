"""Object storage for STEP/GLB/plan files.

Backends:
  STORAGE_BACKEND=local  (default for local dev) — files under STORAGE_DIR
  STORAGE_BACKEND=s3     — AWS S3 bucket (a4u-assets / tool prefix)

S3 layout:
  s3://{S3_BUCKET}/{APP_NAME}/models/...
  s3://{S3_BUCKET}/{APP_NAME}/uploads/...
"""
from __future__ import annotations

import os
from pathlib import Path

# Tool folder under the shared a4u-assets bucket
APP_NAME = (os.environ.get("S3_PREFIX") or os.environ.get("STORAGE_PREFIX") or "ramp-assembler").strip().strip("/")

_client = None
_initialized = False


def _backend() -> str:
    return (os.environ.get("STORAGE_BACKEND") or "local").strip().lower()


def _local_root() -> Path:
    raw = (os.environ.get("STORAGE_DIR") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path(__file__).resolve().parent / "data" / "storage").resolve()


def _bucket() -> str:
    name = (os.environ.get("S3_BUCKET") or "").strip()
    if not name:
        raise RuntimeError("S3_BUCKET is required when STORAGE_BACKEND=s3")
    return name


def _client_s3():
    global _client
    if _client is not None:
        return _client
    import boto3

    kwargs = {}
    region = (os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "").strip()
    if region:
        kwargs["region_name"] = region
    endpoint = (os.environ.get("S3_ENDPOINT_URL") or "").strip()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    _client = boto3.client("s3", **kwargs)
    return _client


def _safe_local_path(key: str) -> Path:
    """Resolve object key under local root; reject path traversal."""
    root = _local_root()
    rel = Path(*[p for p in key.replace("\\", "/").split("/") if p and p != ".."])
    full = (root / rel).resolve()
    if not str(full).startswith(str(root)):
        raise ValueError(f"Invalid storage path: {key}")
    return full


def init_storage(force: bool = False):
    """Prepare local dir or validate S3 bucket; ensure tool prefix exists."""
    global _initialized
    if _initialized and not force:
        return True

    if _backend() == "s3":
        from botocore.exceptions import ClientError

        client = _client_s3()
        bucket = _bucket()
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError as e:
            raise RuntimeError(f"S3 bucket '{bucket}' is not accessible: {e}") from e

        # S3 has no real folders — write a marker so the tool prefix is visible in the console.
        marker_key = f"{APP_NAME}/.keep"
        try:
            client.head_object(Bucket=bucket, Key=marker_key)
        except ClientError:
            client.put_object(
                Bucket=bucket,
                Key=marker_key,
                Body=b"",
                ContentType="application/octet-stream",
            )
    else:
        (_local_root() / APP_NAME).mkdir(parents=True, exist_ok=True)

    _initialized = True
    return True


def put_object(path: str, data: bytes, content_type: str) -> dict:
    init_storage()
    if isinstance(data, str):
        data = data.encode()

    if _backend() == "s3":
        _client_s3().put_object(
            Bucket=_bucket(),
            Key=path,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return {"path": path}

    dest = _safe_local_path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return {"path": path}


def get_object(path: str) -> tuple[bytes, str]:
    """Return (bytes, content_type)."""
    init_storage()
    if _backend() == "s3":
        resp = _client_s3().get_object(Bucket=_bucket(), Key=path)
        content_type = resp.get("ContentType") or "application/octet-stream"
        return resp["Body"].read(), content_type

    dest = _safe_local_path(path)
    if not dest.is_file():
        raise FileNotFoundError(f"Object not found: {path}")
    return dest.read_bytes(), "application/octet-stream"


def object_exists(path: str) -> bool:
    init_storage()
    if _backend() == "s3":
        from botocore.exceptions import ClientError

        try:
            _client_s3().head_object(Bucket=_bucket(), Key=path)
            return True
        except ClientError:
            return False

    return _safe_local_path(path).is_file()
