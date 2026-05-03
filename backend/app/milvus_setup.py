"""Create Milvus collection and indexes if missing."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from pymilvus import DataType, MilvusClient

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger(__name__)


def _build_schema(client: MilvusClient, dim: int, caption_analyzer: bool):
    schema = client.create_schema(auto_id=False, enable_dynamic_field=True)
    schema.add_field("image_id", DataType.VARCHAR, is_primary=True, max_length=64)
    schema.add_field("image_vector", DataType.FLOAT_VECTOR, dim=dim)
    schema.add_field("text_vector", DataType.FLOAT_VECTOR, dim=dim)
    schema.add_field("image_path", DataType.VARCHAR, max_length=512)
    schema.add_field("title", DataType.VARCHAR, max_length=256)
    if caption_analyzer:
        schema.add_field(
            "caption",
            DataType.VARCHAR,
            max_length=2000,
            enable_analyzer=True,
        )
    else:
        schema.add_field("caption", DataType.VARCHAR, max_length=2000)
    schema.add_field("category", DataType.VARCHAR, max_length=32)
    schema.add_field(
        "tags",
        DataType.ARRAY,
        element_type=DataType.VARCHAR,
        max_capacity=20,
        max_length=32,
    )
    schema.add_field("width", DataType.INT32)
    schema.add_field("height", DataType.INT32)
    schema.add_field("file_size", DataType.INT64)
    schema.add_field("mime", DataType.VARCHAR, max_length=64)
    schema.add_field("created_at", DataType.INT64)
    schema.add_field("status", DataType.INT8)
    return schema


def _build_index_params(client: MilvusClient) -> object:
    idx = client.prepare_index_params()
    idx.add_index(
        field_name="image_vector",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 32, "efConstruction": 256},
    )
    idx.add_index(
        field_name="text_vector",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 32, "efConstruction": 256},
    )
    return idx


def ensure_collection(client: MilvusClient, settings: Settings) -> None:
    name = settings.collection_name
    dim = settings.vector_dim
    if client.has_collection(name):
        logger.info("Milvus collection %s already exists", name)
        try:
            client.load_collection(name)
        except Exception as e:  # noqa: BLE001
            logger.warning("load_collection: %s", e)
        return

    caption_analyzer = True
    schema = None
    try:
        schema = _build_schema(client, dim, caption_analyzer=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("Schema with caption analyzer failed, retry plain VARCHAR: %s", e)
        caption_analyzer = False
        schema = _build_schema(client, dim, caption_analyzer=False)

    index_params = _build_index_params(client)
    client.create_collection(
        name,
        schema=schema,
        index_params=index_params,
        consistency_level="Bounded",
    )
    client.load_collection(name)
    logger.info("Created Milvus collection %s (dim=%s, caption_analyzer=%s)", name, dim, caption_analyzer)
