from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends
from pymilvus import MilvusClient

from app.config import Settings, get_settings
from app.embedding import DoubaoVisionEmbedder
from app.milvus_setup import ensure_collection

logger = logging.getLogger(__name__)

_milvus_client: MilvusClient | None = None
_embedder: DoubaoVisionEmbedder | None = None


def get_milvus(settings: Annotated[Settings, Depends(get_settings)]) -> MilvusClient:
    global _milvus_client
    if _milvus_client is None:
        _milvus_client = MilvusClient(uri=settings.milvus_uri)
        ensure_collection(_milvus_client, settings)
    return _milvus_client


def get_embedder(settings: Annotated[Settings, Depends(get_settings)]) -> DoubaoVisionEmbedder:
    global _embedder
    if _embedder is None:
        _embedder = DoubaoVisionEmbedder(settings)
    return _embedder


def reset_clients_for_tests() -> None:
    global _milvus_client, _embedder
    _milvus_client = None
    _embedder = None
