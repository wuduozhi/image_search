"""Text / image / hybrid vector search."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from pymilvus import AnnSearchRequest, MilvusClient, RRFRanker, WeightedRanker

from app.config import Settings, get_settings
from app.deps import get_embedder, get_milvus
from app.embedding import DoubaoVisionEmbedder
from app.response import err_json, ok
from app.util_hits import format_search_hits

logger = logging.getLogger(__name__)

router = APIRouter(tags=["search"])


class TextSearchBody(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(20, ge=1, le=200)
    filter: str = ""


class HybridSearchBody(BaseModel):
    query: str | None = None
    image_url: str | None = None
    weight_img: float = Field(0.5, ge=0.0, le=1.0)
    weight_text_to_img: float = Field(0.3, ge=0.0, le=1.0)
    weight_text_to_text: float = Field(0.2, ge=0.0, le=1.0)
    top_k: int = Field(20, ge=1, le=200)
    filter: str = ""


@router.post("/api/search/text")
async def search_text(
    body: TextSearchBody,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
):
    try:
        qv = await embedder.embed_text(body.query)
    except Exception as e:  # noqa: BLE001
        logger.exception("embed text")
        return err_json(50011, str(e), 502)
    lim = body.top_k
    try:
        res = client.search(
            collection_name=settings.collection_name,
            data=[qv],
            anns_field="image_vector",
            limit=lim,
            filter=body.filter or None,
            search_params={"metric_type": "COSINE", "params": {"ef": 128}},
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "category",
                "tags",
                "caption",
                "width",
                "height",
            ],
        )
    except Exception as e:  # noqa: BLE001
        logger.exception("search")
        return err_json(50012, str(e), 500)
    hits = res[0] if res else []
    return ok(format_search_hits(list(hits), settings))


@router.post("/api/search/image")
async def search_image(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
    file: UploadFile | None = File(None),
    image_url: str | None = Form(None),
    top_k: int = Form(20),
):
    if not file and not image_url:
        return err_json(40008, "file or image_url required", 400)
    try:
        if file and file.filename:
            qv = await embedder.embed_image_bytes(
                await file.read(),
                (file.content_type or "image/jpeg").split(";")[0].strip(),
            )
        elif image_url:
            qv = await embedder.embed_image_url(image_url)
        else:
            return err_json(40008, "file or image_url required", 400)
    except Exception as e:  # noqa: BLE001
        logger.exception("embed image")
        return err_json(50013, str(e), 502)
    lim = max(1, min(200, int(top_k)))
    try:
        res = client.search(
            collection_name=settings.collection_name,
            data=[qv],
            anns_field="image_vector",
            limit=lim,
            search_params={"metric_type": "COSINE", "params": {"ef": 128}},
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "category",
                "tags",
                "caption",
                "width",
                "height",
            ],
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50014, str(e), 500)
    hits = res[0] if res else []
    return ok(format_search_hits(list(hits), settings))


@router.post("/api/search/hybrid")
async def search_hybrid(
    body: HybridSearchBody,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
):
    reqs: list[AnnSearchRequest] = []
    single_data: list[float] | None = None
    single_field: str | None = None
    flt = body.filter or ""
    expr = flt if flt else None
    lim_each = min(80, max(body.top_k * 3, 30))

    try:
        if body.image_url:
            iv = await embedder.embed_image_url(body.image_url)
            if not body.query:
                single_data, single_field = iv, "image_vector"
            reqs.append(
                AnnSearchRequest(
                    data=[iv],
                    anns_field="image_vector",
                    param={"metric_type": "COSINE", "params": {"ef": 128}},
                    limit=lim_each,
                    expr=expr,
                )
            )
        if body.query:
            tv = await embedder.embed_text(body.query)
            reqs.append(
                AnnSearchRequest(
                    data=[tv],
                    anns_field="image_vector",
                    param={"metric_type": "COSINE", "params": {"ef": 128}},
                    limit=lim_each,
                    expr=expr,
                )
            )
            reqs.append(
                AnnSearchRequest(
                    data=[tv],
                    anns_field="text_vector",
                    param={"metric_type": "COSINE", "params": {"ef": 128}},
                    limit=lim_each,
                    expr=expr,
                )
            )
    except Exception as e:  # noqa: BLE001
        logger.exception("hybrid embed")
        return err_json(50015, str(e), 502)

    if not reqs:
        return err_json(40009, "query and/or image_url required", 400)

    out_fields = [
        "image_id",
        "image_path",
        "title",
        "category",
        "tags",
        "caption",
        "width",
        "height",
    ]
    try:
        if len(reqs) == 1 and single_data is not None and single_field is not None:
            res = client.search(
                collection_name=settings.collection_name,
                data=[single_data],
                anns_field=single_field,
                limit=body.top_k,
                filter=body.filter or None,
                search_params={"metric_type": "COSINE", "params": {"ef": 128}},
                output_fields=out_fields,
            )
        elif len(reqs) == 3:
            ranker = WeightedRanker(
                body.weight_img,
                body.weight_text_to_img,
                body.weight_text_to_text,
            )
            res = client.hybrid_search(
                collection_name=settings.collection_name,
                reqs=reqs,
                ranker=ranker,
                limit=body.top_k,
                output_fields=out_fields,
            )
        else:
            res = client.hybrid_search(
                collection_name=settings.collection_name,
                reqs=reqs,
                ranker=RRFRanker(60),
                limit=body.top_k,
                output_fields=out_fields,
            )
    except Exception as e:  # noqa: BLE001
        logger.exception("hybrid search")
        return err_json(50016, str(e), 500)
    hits = res[0] if res else []
    return ok(format_search_hits(list(hits), settings))
