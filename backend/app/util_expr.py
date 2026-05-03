"""Milvus boolean expression helpers."""

from __future__ import annotations

import re


def escape_string(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def build_list_filter(
    category: str | None,
    tag: str | None,
    keyword: str | None,
    status: int | None = None,
) -> str:
    parts: list[str] = ['image_id != ""']
    if category:
        parts.append(f'category == "{escape_string(category)}"')
    if tag:
        parts.append(f'array_contains(tags, "{escape_string(tag)}")')
    if keyword:
        kw = escape_string(keyword)
        parts.append(f'(str_contains(title, "{kw}") or str_contains(caption, "{kw}"))')
    if status is not None:
        parts.append(f"status == {int(status)}")
    return " && ".join(parts)


_SAFE_ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def assert_safe_image_id(image_id: str) -> str:
    if not _SAFE_ID.match(image_id or ""):
        raise ValueError("invalid image_id")
    return image_id
