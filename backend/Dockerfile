FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "fastapi>=0.115.0" \
    "uvicorn[standard]>=0.32.0" \
    "httpx>=0.27.0" \
    "tenacity>=9.0.0" \
    "pymilvus>=2.6.0,<3" \
    "pillow>=11.0.0" \
    "python-multipart>=0.0.12" \
    "pydantic-settings>=2.6.0" \
    "numpy>=2.0.0" \
    "umap-learn>=0.5.6"

COPY app /app/app

ENV STORAGE_DIR=/app/storage
RUN mkdir -p /app/storage

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
