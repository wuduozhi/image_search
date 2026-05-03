"""Format Milvus search / hybrid hits for API responses."""

from __future__ import annotations

from typing import Any

from app.config import Settings


def _entity(hit: Any) -> dict[str, Any]:
    if isinstance(hit, dict):
        e = hit.get("entity")
        if isinstance(e, dict):
            return e
        return {}
    e = getattr(hit, "entity", None)
    if isinstance(e, dict):
        return e
    return {}


def _distance(hit: Any) -> float:
    if isinstance(hit, dict):
        return float(hit.get("distance", 0.0))
    return float(getattr(hit, "distance", 0.0))


def public_image_url(settings: Settings, image_path: str) -> str:
    rel = (image_path or "").lstrip("/")
    return f"{settings.static_url_prefix.rstrip('/')}/{rel}"


def format_search_hits(hits: list[Any], settings: Settings) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for h in hits:
        ent = _entity(h)
        dist = _distance(h)
        score = max(0.0, min(1.0, 1.0 - dist))
        path = ent.get("image_path") or ""
        rows.append(
            {
                "image_id": ent.get("image_id"),
                "image_path": path,
                "image_url": public_image_url(settings, path) if path else "",
                "title": ent.get("title"),
                "category": ent.get("category"),
                "tags": ent.get("tags") or [],
                "caption": ent.get("caption"),
                "width": ent.get("width"),
                "height": ent.get("height"),
                "score": round(score, 4),
                "distance": round(dist, 6),
            }
        )
    return rows
