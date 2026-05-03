"""Collection / entity admin and visualization."""

from __future__ import annotations

import logging
import math
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from pymilvus import MilvusClient

from app.config import Settings, get_settings
from app.deps import get_milvus
from app.response import err_json, ok
from app.util_expr import assert_safe_image_id, build_list_filter
from app.util_hits import public_image_url

logger = logging.getLogger(__name__)

router = APIRouter(tags=["admin"])


def _vector_preview(vec: list[float] | None, preview_dim: int) -> tuple[list[float], float]:
    if not vec:
        return [], 0.0
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    return [float(x) for x in vec[:preview_dim]], float(norm)


@router.get("/api/admin/collection")
async def admin_collection(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    name = settings.collection_name
    try:
        desc = client.describe_collection(name)
        stats = client.get_collection_stats(name)
        indexes = client.list_indexes(name)
        index_details: list[Any] = []
        for idx_name in indexes or []:
            try:
                index_details.append(client.describe_index(name, idx_name))
            except Exception as e:  # noqa: BLE001
                index_details.append({"name": idx_name, "error": str(e)})
    except Exception as e:  # noqa: BLE001
        logger.exception("admin collection")
        return err_json(50020, str(e), 500)
    return ok(
        {
            "collection_name": name,
            "schema": desc,
            "row_count": stats.get("row_count") if isinstance(stats, dict) else stats,
            "indexes": index_details,
        }
    )


@router.get("/api/admin/entities")
async def admin_entities(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category: str | None = None,
    preview_dim: int = Query(16, ge=4, le=256),
):
    flt = build_list_filter(category, None, None, None)
    offset = (page - 1) * size
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=flt,
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "category",
                "tags",
                "created_at",
                "image_vector",
                "text_vector",
            ],
            limit=size,
            offset=offset,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50021, str(e), 500)

    rows_out: list[dict[str, Any]] = []
    for r in res or []:
        iv, tv = r.get("image_vector"), r.get("text_vector")
        iv_p, iv_n = _vector_preview(iv if isinstance(iv, list) else [], preview_dim)
        tv_p, tv_n = _vector_preview(tv if isinstance(tv, list) else [], preview_dim)
        path = r.get("image_path") or ""
        rows_out.append(
            {
                "image_id": r.get("image_id"),
                "image_path": path,
                "image_url": public_image_url(settings, path) if path else "",
                "title": r.get("title"),
                "category": r.get("category"),
                "tags": r.get("tags") or [],
                "created_at": r.get("created_at"),
                "image_vector_preview": iv_p,
                "image_vector_norm": iv_n,
                "text_vector_preview": tv_p,
                "text_vector_norm": tv_n,
            }
        )
    rows_out.sort(key=lambda x: int(x.get("created_at") or 0), reverse=True)
    return ok({"items": rows_out, "page": page, "size": size})


@router.get("/api/admin/entities/{image_id}/vector")
async def admin_entity_vector(
    image_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    field: str = Query("image_vector", pattern="^(image_vector|text_vector)$"),
):
    try:
        assert_safe_image_id(image_id)
    except ValueError:
        return err_json(40005, "invalid id", 400)
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=f'image_id == "{image_id}"',
            output_fields=["image_id", "image_vector", "text_vector"],
            limit=1,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50022, str(e), 500)
    if not res:
        return err_json(40402, "not found", 404)
    vec = res[0].get(field)
    if not isinstance(vec, list):
        return err_json(50023, "vector missing", 500)
    return ok({"image_id": image_id, "field": field, "vector": vec})


class VisualizeBody(BaseModel):
    category: str | None = None
    sample_size: int = Field(500, ge=10, le=2000)


@router.post("/api/admin/visualize")
async def admin_visualize(
    body: VisualizeBody,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    try:
        import umap
    except ImportError:
        return err_json(50024, "umap-learn not installed", 500)

    flt = build_list_filter(body.category, None, None, None)
    try:
        rows = client.query(
            collection_name=settings.collection_name,
            filter=flt,
            output_fields=["image_id", "image_path", "category", "image_vector"],
            limit=body.sample_size,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50025, str(e), 500)
    if not rows:
        return ok([])
    X_list: list[list[float]] = []
    meta: list[dict[str, Any]] = []
    for r in rows:
        v = r.get("image_vector")
        if isinstance(v, list) and v:
            X_list.append([float(x) for x in v])
            meta.append(
                {
                    "image_id": r.get("image_id"),
                    "image_path": r.get("image_path"),
                    "category": r.get("category"),
                }
            )
    if len(X_list) < 5:
        return err_json(40010, "not enough vectors", 400)
    X = np.array(X_list, dtype=np.float32)
    reducer = umap.UMAP(n_components=2, metric="cosine", random_state=42)
    try:
        coords = reducer.fit_transform(X)
    except Exception as e:  # noqa: BLE001
        logger.exception("umap")
        return err_json(50026, str(e), 500)
    out = []
    for m, c in zip(meta, coords, strict=True):
        out.append(
            {
                **m,
                "image_url": public_image_url(settings, m.get("image_path") or ""),
                "x": float(c[0]),
                "y": float(c[1]),
            }
        )
    return ok(out)


class RebuildBody(BaseModel):
    field_name: str | None = Field(None, description="vector field to rebuild; default all")


@router.post("/api/admin/index/rebuild")
async def admin_index_rebuild(
    body: RebuildBody,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    name = settings.collection_name
    try:
        try:
            client.release_collection(name)
        except Exception:  # noqa: BLE001
            pass
        indexes = client.list_indexes(name) or []
        for idx_name in indexes:
            try:
                client.drop_index(collection_name=name, index_name=idx_name)
            except Exception as e:  # noqa: BLE001
                logger.warning("drop_index %s: %s", idx_name, e)
        idx = client.prepare_index_params()
        fields = (
            [body.field_name]
            if body.field_name in ("image_vector", "text_vector")
            else ["image_vector", "text_vector"]
        )
        for fn in fields:
            idx.add_index(
                field_name=fn,
                index_type="HNSW",
                metric_type="COSINE",
                params={"M": 32, "efConstruction": 256},
            )
        client.create_index(name, index_params=idx)
        client.load_collection(name)
    except Exception as e:  # noqa: BLE001
        logger.exception("rebuild index")
        return err_json(50027, str(e), 500)
    return ok({"rebuilt": True})


@router.post("/api/admin/collection/load")
async def admin_collection_load(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    try:
        client.load_collection(settings.collection_name)
    except Exception as e:  # noqa: BLE001
        return err_json(50028, str(e), 500)
    return ok({"loaded": True})


@router.post("/api/admin/collection/release")
async def admin_collection_release(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    try:
        client.release_collection(settings.collection_name)
    except Exception as e:  # noqa: BLE001
        return err_json(50029, str(e), 500)
    return ok({"released": True})
