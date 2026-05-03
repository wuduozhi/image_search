from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_storage_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "storage"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ark_api_key: str = ""
    ark_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    ark_model: str = "doubao-embedding-vision-250328"

    milvus_uri: str = "http://localhost:19530"
    collection_name: str = "multimodal_images"
    vector_dim: int = 3072

    storage_dir: Path = Field(default_factory=_default_storage_dir)
    static_url_prefix: str = "/static"

    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    embed_timeout: float = 60.0
    embed_max_concurrency: int = 8

    max_upload_mb: int = 10
    batch_max_files: int = 50


@lru_cache
def get_settings() -> Settings:
    return Settings()
