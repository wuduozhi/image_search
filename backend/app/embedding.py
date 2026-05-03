"""Volcengine Ark multimodal embeddings."""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings

logger = logging.getLogger(__name__)


def _parse_embedding_payload(data: dict[str, Any]) -> list[float]:
    """Parse Ark / OpenAI-style embedding responses."""
    inner = data.get("data")
    if inner is None:
        raise ValueError("missing 'data' in embedding response")
    if isinstance(inner, dict) and "embedding" in inner:
        emb = inner["embedding"]
        if isinstance(emb, list):
            return [float(x) for x in emb]
    if isinstance(inner, list) and inner:
        first = inner[0]
        if isinstance(first, dict) and "embedding" in first:
            emb = first["embedding"]
            return [float(x) for x in emb]
    raise ValueError(f"unrecognized embedding shape: keys={list(data.keys())}")


class DoubaoVisionEmbedder:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._sem = asyncio.Semaphore(settings.embed_max_concurrency)
        self._client = httpx.AsyncClient(
            base_url=settings.ark_base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {settings.ark_api_key}"},
            timeout=settings.embed_timeout,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @retry(
        reraise=True,
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
    )
    async def _post_embed(self, inputs: list[dict[str, Any]]) -> list[float]:
        if not self._settings.ark_api_key:
            raise ValueError("ARK_API_KEY is not set")
        payload = {
            "model": self._settings.ark_model,
            "input": inputs,
            "encoding_format": "float",
        }
        async with self._sem:
            resp = await self._client.post("/embeddings/multimodal", json=payload)
        if resp.status_code == 429:
            resp.raise_for_status()
        resp.raise_for_status()
        body = resp.json()
        return _parse_embedding_payload(body)

    async def embed_text(self, text: str) -> list[float]:
        return await self._post_embed([{"type": "text", "text": text}])

    async def embed_image_bytes(self, img_bytes: bytes, mime: str = "image/jpeg") -> list[float]:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        url = f"data:{mime};base64,{b64}"
        return await self._post_embed([{"type": "image_url", "image_url": {"url": url}}])

    async def embed_image_url(self, url: str) -> list[float]:
        return await self._post_embed([{"type": "image_url", "image_url": {"url": url}}])

    async def embed_multimodal(self, text: str | None, image_url: str | None) -> list[float]:
        parts: list[dict[str, Any]] = []
        if text:
            parts.append({"type": "text", "text": text})
        if image_url:
            parts.append({"type": "image_url", "image_url": {"url": image_url}})
        if not parts:
            raise ValueError("multimodal input requires text and/or image_url")
        return await self._post_embed(parts)
