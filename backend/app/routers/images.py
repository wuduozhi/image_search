"""Image CRUD, batch upload, export."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import time
import uuid
import zipfile
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse
from PIL import Image
from pymilvus import MilvusClient

from app.config import Settings, get_settings
from app.deps import get_embedder, get_milvus
from app.embedding import DoubaoVisionEmbedder
from app.response import err_json, ok
from app.util_expr import assert_safe_image_id, build_list_filter
from app.util_hits import public_image_url

logger = logging.getLogger(__name__)

router = APIRouter(tags=["images"])

_jobs: dict[str, dict[str, Any]] = {}


def _ext_from_filename(name: str) -> str:
    if "." in name:
        return name.rsplit(".", 1)[-1].lower()[:10]
    return "bin"


def _allowed_mime(mime: str | None) -> bool:
    if not mime:
        return True
    return mime.split(";")[0].strip().lower() in {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "application/octet-stream",
    }


async def _persist_and_index_one(
    *,
    settings: Settings,
    client: MilvusClient,
    embedder: DoubaoVisionEmbedder,
    img_bytes: bytes,
    filename: str,
    content_type: str | None,
    title: str,
    category: str,
    caption: str,
    tags: list[str],
) -> str:
    max_b = settings.max_upload_mb * 1024 * 1024
    if len(img_bytes) > max_b:
        raise ValueError(f"file exceeds {settings.max_upload_mb}MB")

    try:
        img = Image.open(io.BytesIO(img_bytes))
        img.verify()
    except Exception as e:  # noqa: BLE001
        raise ValueError("invalid image file") from e

    img = Image.open(io.BytesIO(img_bytes))
    width, height = img.size

    image_id = str(uuid.uuid4())
    ext = _ext_from_filename(filename)
    rel_path = f"{image_id}.{ext}"
    abs_path = settings.storage_dir / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(img_bytes)

    mime = (content_type or "application/octet-stream").split(";")[0].strip()
    text_for_emb = (caption or title or "image").strip() or "image"

    image_vector, text_vector = await asyncio.gather(
        embedder.embed_image_bytes(img_bytes, mime if mime.startswith("image/") else "image/jpeg"),
        embedder.embed_text(text_for_emb),
    )

    row = {
        "image_id": image_id,
        "image_vector": image_vector,
        "text_vector": text_vector,
        "image_path": rel_path,
        "title": title or filename,
        "caption": caption or "",
        "category": category or "default",
        "tags": tags or [],
        "width": int(width),
        "height": int(height),
        "file_size": len(img_bytes),
        "mime": mime,
        "created_at": int(time.time()),
        "status": 0,
    }
    client.insert(settings.collection_name, [row])
    return image_id


def _row_to_api(settings: Settings, r: dict[str, Any]) -> dict[str, Any]:
    path = r.get("image_path") or ""
    return {
        "image_id": r.get("image_id"),
        "image_path": path,
        "image_url": public_image_url(settings, path) if path else "",
        "title": r.get("title"),
        "caption": r.get("caption"),
        "category": r.get("category"),
        "tags": r.get("tags") or [],
        "width": r.get("width"),
        "height": r.get("height"),
        "file_size": r.get("file_size"),
        "mime": r.get("mime"),
        "created_at": r.get("created_at"),
        "status": r.get("status"),
    }


@router.post("/api/images")
async def upload_image(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
    file: UploadFile = File(...),
    title: str = Form(""),
    category: str = Form("default"),
    caption: str = Form(""),
    tags: str = Form("[]"),
):
    if not _allowed_mime(file.content_type):
        return err_json(40001, "unsupported file type", 415)
    try:
        tag_list = json.loads(tags) if tags else []
        if not isinstance(tag_list, list):
            tag_list = []
        tag_list = [str(t)[:32] for t in tag_list][:20]
    except json.JSONDecodeError:
        tag_list = []
    img_bytes = await file.read()
    try:
        image_id = await _persist_and_index_one(
            settings=settings,
            client=client,
            embedder=embedder,
            img_bytes=img_bytes,
            filename=file.filename or "image",
            content_type=file.content_type,
            title=title,
            category=category,
            caption=caption,
            tags=tag_list,
        )
    except ValueError as e:
        return err_json(40002, str(e), 400)
    except Exception as e:  # noqa: BLE001
        logger.exception("upload failed")
        return err_json(50001, str(e), 500)
    return ok({"image_id": image_id})


async def _run_batch_job(
    job_id: str,
    settings: Settings,
    client: MilvusClient,
    embedder: DoubaoVisionEmbedder,
    items: list[tuple[bytes, str, str | None]],
) -> None:
    job = _jobs[job_id]
    sem = asyncio.Semaphore(min(10, settings.embed_max_concurrency))

    async def one(ib: bytes, fn: str, ct: str | None) -> None:
        async with sem:
            await _persist_and_index_one(
                settings=settings,
                client=client,
                embedder=embedder,
                img_bytes=ib,
                filename=fn,
                content_type=ct,
                title="",
                category="default",
                caption="",
                tags=[],
            )

    total = len(items)
    job["total"] = total
    done = 0
    errors: list[str] = []
    for ib, fn, ct in items:
        try:
            await one(ib, fn, ct)
            done += 1
            job["done"] = done
        except Exception as e:  # noqa: BLE001
            errors.append(f"{fn}: {e}")
            job["errors"] = errors
            job["failed"] = job.get("failed", 0) + 1
    job["status"] = "completed" if not errors else "completed_with_errors"
    job["done"] = total


@router.post("/api/images:batch")
async def batch_upload(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
    files: Annotated[list[UploadFile], File()] = [],
    zip_file: UploadFile | None = File(None),
):
    items: list[tuple[bytes, str, str | None]] = []
    if zip_file and zip_file.filename:
        zbytes = await zip_file.read()
        if len(zbytes) > settings.max_upload_mb * 1024 * 1024 * 5:
            return err_json(40003, "zip too large", 400)
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            for name in zf.namelist():
                if name.endswith("/"):
                    continue
                lower = name.lower()
                if not lower.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                    continue
                data = zf.read(name)
                items.append((data, name.rsplit("/", 1)[-1], "application/octet-stream"))
    for f in files[: settings.batch_max_files]:
        if not f.filename:
            continue
        if not _allowed_mime(f.content_type):
            continue
        data = await f.read()
        items.append((data, f.filename, f.content_type))

    if not items:
        return err_json(40004, "no images in batch", 400)
    if len(items) > settings.batch_max_files:
        items = items[: settings.batch_max_files]

    job_id = str(uuid.uuid4())
    _jobs[job_id] = {
        "status": "running",
        "total": 0,
        "done": 0,
        "failed": 0,
        "errors": [],
    }

    async def runner() -> None:
        await _run_batch_job(job_id, settings, client, embedder, items)

    asyncio.create_task(runner())
    return ok({"job_id": job_id})


@router.get("/api/batch-jobs/{job_id}")
async def batch_job_status(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        return err_json(40401, "job not found", 404)
    return ok(job)


@router.get("/api/images")
async def list_images(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    category: str | None = None,
    tag: str | None = None,
    keyword: str | None = None,
):
    flt = build_list_filter(category, tag, keyword, None)
    offset = (page - 1) * size
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=flt,
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "caption",
                "category",
                "tags",
                "width",
                "height",
                "file_size",
                "mime",
                "created_at",
                "status",
            ],
            limit=size,
            offset=offset,
        )
    except Exception as e:  # noqa: BLE001
        logger.exception("list query")
        return err_json(50002, str(e), 500)

    res_sorted = sorted(res or [], key=lambda r: int(r.get("created_at") or 0), reverse=True)
    return ok({"items": [_row_to_api(settings, r) for r in res_sorted], "page": page, "size": size})


@router.get("/api/images/export")
async def export_images(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    fmt: str = Query("json", pattern="^(json|csv)$"),
    category: str | None = None,
    tag: str | None = None,
    keyword: str | None = None,
):
    flt = build_list_filter(category, tag, keyword, None)
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=flt,
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "caption",
                "category",
                "tags",
                "width",
                "height",
                "file_size",
                "mime",
                "created_at",
                "status",
            ],
            limit=10_000,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50003, str(e), 500)

    rows = [_row_to_api(settings, r) for r in (res or [])]
    if fmt == "json":
        return StreamingResponse(
            iter([json.dumps(rows, ensure_ascii=False)]),
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=images.json"},
        )
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return PlainTextResponse(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=images.csv"},
    )


@router.get("/api/images/{image_id}")
async def get_image(
    image_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    try:
        assert_safe_image_id(image_id)
    except ValueError:
        return err_json(40005, "invalid id", 400)
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=f'image_id == "{image_id}"',
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "caption",
                "category",
                "tags",
                "width",
                "height",
                "file_size",
                "mime",
                "created_at",
                "status",
            ],
            limit=1,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50004, str(e), 500)
    if not res:
        return err_json(40402, "not found", 404)
    return ok(_row_to_api(settings, res[0]))


@router.patch("/api/images/{image_id}")
async def patch_image(
    image_id: str,
    body: dict[str, Any],
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
    embedder: Annotated[DoubaoVisionEmbedder, Depends(get_embedder)],
):
    try:
        assert_safe_image_id(image_id)
    except ValueError:
        return err_json(40005, "invalid id", 400)
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=f'image_id == "{image_id}"',
            output_fields=[
                "image_id",
                "image_path",
                "title",
                "caption",
                "category",
                "tags",
                "width",
                "height",
                "file_size",
                "mime",
                "created_at",
                "status",
                "image_vector",
                "text_vector",
            ],
            limit=1,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50005, str(e), 500)
    if not res:
        return err_json(40402, "not found", 404)
    cur = dict(res[0])
    title = body.get("title", cur.get("title"))
    caption = body.get("caption", cur.get("caption"))
    category = body.get("category", cur.get("category"))
    tags = body.get("tags", cur.get("tags"))
    if tags is not None and not isinstance(tags, list):
        return err_json(40006, "tags must be a list", 400)
    tags = [str(t)[:32] for t in (tags or [])][:20]

    need_text = body.get("title") is not None or body.get("caption") is not None
    text_vector = cur.get("text_vector")
    if need_text:
        text_for_emb = (caption or title or "image").strip() or "image"
        try:
            text_vector = await embedder.embed_text(text_for_emb)
        except Exception as e:  # noqa: BLE001
            logger.exception("re-embed text")
            return err_json(50006, str(e), 500)

    row = {
        "image_id": image_id,
        "image_vector": cur.get("image_vector"),
        "text_vector": text_vector,
        "image_path": cur.get("image_path"),
        "title": title,
        "caption": caption or "",
        "category": category or "default",
        "tags": tags,
        "width": cur.get("width"),
        "height": cur.get("height"),
        "file_size": cur.get("file_size"),
        "mime": cur.get("mime"),
        "created_at": cur.get("created_at"),
        "status": int(body.get("status", cur.get("status", 0))),
    }
    try:
        client.upsert(settings.collection_name, [row])
    except Exception as e:  # noqa: BLE001
        return err_json(50007, str(e), 500)
    return ok({"image_id": image_id})


@router.delete("/api/images/{image_id}")
async def delete_image(
    image_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    try:
        assert_safe_image_id(image_id)
    except ValueError:
        return err_json(40005, "invalid id", 400)
    try:
        res = client.query(
            collection_name=settings.collection_name,
            filter=f'image_id == "{image_id}"',
            output_fields=["image_path"],
            limit=1,
        )
    except Exception as e:  # noqa: BLE001
        return err_json(50008, str(e), 500)
    if not res:
        return err_json(40402, "not found", 404)
    rel = res[0].get("image_path") or ""
    try:
        client.delete(settings.collection_name, ids=[image_id])
    except Exception as e:  # noqa: BLE001
        return err_json(50009, str(e), 500)
    if rel:
        p = settings.storage_dir / rel
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    return ok({"deleted": image_id})


@router.post("/api/images:bulkDelete")
async def bulk_delete(
    body: dict[str, Any],
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[MilvusClient, Depends(get_milvus)],
):
    ids = body.get("ids") or []
    if not isinstance(ids, list) or not ids:
        return err_json(40007, "ids required", 400)
    paths: list[str] = []
    safe_ids: list[str] = []
    for i in ids[:500]:
        try:
            safe_ids.append(assert_safe_image_id(str(i)))
        except ValueError:
            continue
    if not safe_ids:
        return err_json(40007, "no valid ids", 400)
    for image_id in safe_ids:
        try:
            res = client.query(
                collection_name=settings.collection_name,
                filter=f'image_id == "{image_id}"',
                output_fields=["image_path"],
                limit=1,
            )
            if res and res[0].get("image_path"):
                paths.append(res[0]["image_path"])
        except Exception:  # noqa: BLE001
            continue
    try:
        client.delete(settings.collection_name, ids=safe_ids)
    except Exception as e:  # noqa: BLE001
        return err_json(50010, str(e), 500)
    for rel in paths:
        try:
            (settings.storage_dir / rel).unlink(missing_ok=True)
        except OSError:
            pass
    return ok({"deleted": len(safe_ids)})
