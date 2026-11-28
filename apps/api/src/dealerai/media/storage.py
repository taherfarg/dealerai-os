"""Object storage for vehicle media and rendered creative.

Supabase Storage over HTTP. Paths are `{tenant_id}/{kind}/{yyyy}/{mm}/{ulid}.{ext}`
so a tenant's objects are contiguous and a bucket listing cannot accidentally
walk across tenants.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from ..config import get_settings, repo_root
from ..core.errors import AppError


class StorageUnavailable(AppError):
    status = 503
    slug = "storage-unavailable"
    title = "Object storage is not configured"


class ObjectNotFound(AppError):
    status = 404
    slug = "object-not-found"
    title = "No such stored object"


BUCKET = "media"

#: What WhatsApp sends, mapped to the extension a stored object gets.
_EXTENSIONS = {
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/aac": "aac",
    "audio/amr": "amr",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "video/mp4": "mp4",
    "video/3gpp": "3gp",
    "application/pdf": "pdf",
}


def extension_for(mime: str, filename: str | None = None) -> str:
    """The customer's own extension when it is sane, otherwise the type's."""
    if filename and "." in filename:
        extension = filename.rsplit(".", 1)[1].lower()
        if extension.isalnum() and len(extension) <= 8:
            return extension
    return _EXTENSIONS.get(mime.split(";")[0].strip().lower(), "bin")


def _local_root() -> Path | None:
    """STORAGE_DIR, when set: objects on disk, for a laptop with no Supabase project."""
    settings = get_settings()
    if not settings.storage_dir:
        return None
    if not settings.is_local:
        raise StorageUnavailable("STORAGE_DIR is for local development only")
    root = Path(settings.storage_dir)
    return root if root.is_absolute() else repo_root() / root


def _local_path(root: Path, storage_path: str) -> Path:
    path = (root / storage_path.lstrip("/")).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ObjectNotFound(storage_path)
    return path


def _read(root: Path, storage_path: str) -> bytes:
    path = _local_path(root, storage_path)
    if not path.is_file():
        raise ObjectNotFound(storage_path)
    return path.read_bytes()


def _write(root: Path, storage_path: str, data: bytes) -> None:
    path = _local_path(root, storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise StorageUnavailable(f"object already exists: {storage_path}") from exc


def _base_url() -> str:
    url = get_settings().supabase_url
    if not url:
        raise StorageUnavailable("SUPABASE_URL is not set")
    return url.rstrip("/")


def _auth() -> dict[str, str]:
    """The server's own key, in both headers: Supabase's gateway reads an
    `sb_secret_…` key from `apikey` (and a legacy service-role JWT from
    either). The bucket is private, so nothing else gets in."""
    key = get_settings().supabase_secret_key
    if not key:
        raise StorageUnavailable("SUPABASE_SECRET_KEY is not set")
    return {"apikey": key, "Authorization": f"Bearer {key}"}


async def download(storage_path: str) -> bytes:
    """Fetch an object's bytes.

    A storage path is not a capability: every caller has read it from a row
    under row-level security, or verified a link the API signed (media/links.py).
    """
    root = _local_root()
    if root is not None:
        return await asyncio.to_thread(_read, root, storage_path)

    url = f"{_base_url()}/storage/v1/object/{BUCKET}/{storage_path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=_auth())
    if response.status_code == 404:
        raise ObjectNotFound(storage_path)
    response.raise_for_status()
    return response.content


def object_path(tenant_id: UUID, kind: str, extension: str, *, when: datetime | None = None) -> str:
    """`{tenant}/{kind}/{yyyy}/{mm}/{ulid}.{ext}` — docs/01 § Storage.

    Tenant first so a bucket listing cannot walk across tenants, then date so a
    prefix is a natural retention boundary. The random tail is what makes every
    render a new object: originals are never overwritten, so a rollback is a
    pointer change rather than a re-render.
    """
    now = when or datetime.now(UTC)
    return f"{tenant_id}/{kind}/{now:%Y}/{now:%m}/{uuid4().hex}.{extension.lstrip('.')}"


async def upload(storage_path: str, data: bytes, *, content_type: str) -> str:
    """Store an object and return its path, which every caller builds with
    `object_path` from the tenant it is acting for."""
    root = _local_root()
    if root is not None:
        await asyncio.to_thread(_write, root, storage_path, data)
        return storage_path

    url = f"{_base_url()}/storage/v1/object/{BUCKET}/{storage_path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            url,
            content=data,
            headers={
                **_auth(),
                "Content-Type": content_type,
                # Renders are never overwritten, so a collision is a bug worth
                # hearing about rather than something to paper over.
                "x-upsert": "false",
            },
        )
    if response.status_code >= 400:
        raise StorageUnavailable(f"upload failed ({response.status_code}): {response.text[:300]}")
    return storage_path


def _unlink_all(root: Path, storage_paths: list[str]) -> None:
    for storage_path in storage_paths:
        _local_path(root, storage_path).unlink(missing_ok=True)


async def remove(storage_paths: list[str]) -> None:
    """Delete objects. One that is already gone is not an error: an erasure is
    retried, and the second attempt must not fail on what the first finished."""
    if not storage_paths:
        return
    root = _local_root()
    if root is not None:
        await asyncio.to_thread(_unlink_all, root, storage_paths)
        return

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.request(
            "DELETE",
            f"{_base_url()}/storage/v1/object/{BUCKET}",
            json={"prefixes": [path.lstrip("/") for path in storage_paths]},
            headers=_auth(),
        )
    if response.status_code >= 400:
        raise StorageUnavailable(f"delete failed ({response.status_code}): {response.text[:300]}")
