"""Supabase Storage is reached with the server's own key, and no other."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from dealerai.config import get_settings
from dealerai.media import storage

SECRET = "sb_secret_" + "not-a-real-key"


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Every request storage makes, answered 200 without leaving the machine."""
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b"bytes")

    real = httpx.AsyncClient

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer), **kwargs)

    monkeypatch.setattr(storage.httpx, "AsyncClient", client)
    monkeypatch.setattr(get_settings(), "storage_dir", None)
    monkeypatch.setattr(get_settings(), "supabase_url", "https://abcdefghijklmnop.supabase.co")
    monkeypatch.setattr(get_settings(), "supabase_secret_key", SECRET)
    return requests


async def test_every_call_carries_the_secret_key(seen: list[httpx.Request]) -> None:
    await storage.upload("t/voice/2026/11/a.ogg", b"ogg", content_type="audio/ogg")
    await storage.download("t/voice/2026/11/a.ogg")
    await storage.remove(["t/voice/2026/11/a.ogg"])

    assert len(seen) == 3
    for request in seen:
        assert request.headers["apikey"] == SECRET
        assert request.headers["authorization"] == f"Bearer {SECRET}"


async def test_no_key_is_refused_before_anything_is_sent(
    seen: list[httpx.Request], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "supabase_secret_key", None)
    with pytest.raises(storage.StorageUnavailable, match="SUPABASE_SECRET_KEY"):
        await storage.download("t/voice/2026/11/a.ogg")
    assert seen == []
