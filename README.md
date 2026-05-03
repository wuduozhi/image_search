# 多模态图文搜索引擎

本地可部署的多模态图库：**以文搜图**、**以图搜图**、**图文混合**检索，基于 [火山方舟 Doubao-embedding-vision](https://www.volcengine.com/) 与 [Milvus](https://milvus.io/)，提供 **FastAPI** 后端与 **React + Ant Design** 前端。

## 仓库结构

- `backend/` — FastAPI 应用（`uvicorn app.main:app`）
- `web/` — Vite + React 前端
- `storage/` — 本地图片文件（默认，可通过环境变量修改）
- `docker-compose.yml` — Milvus + MinIO + etcd + API + Nginx 前端

## 前置条件

- Docker / Docker Compose（一键全栈）
- 或本地：Python 3.11+、[uv](https://github.com/astral-sh/uv)、Node 20+、单独运行的 Milvus 2.6

## 一键启动（推荐）

1. 复制环境变量并填写方舟 API Key：

   ```bash
   cp .env.example .env
   # 编辑 .env，设置 ARK_API_KEY；ARK_MODEL 需与控制台推理接入点一致
   ```

2. 启动：

   ```bash
   docker compose up -d --build
   ```

3. 浏览器访问 **http://localhost:3000**（Nginx 反代 `/api` 与 `/static` 到后端）。  
   直接调 API：**http://localhost:8000/docs**

说明：首次启动 Milvus 可能需要数十秒；若 embedding 返回向量维度与默认 `3072` 不一致，请在 `.env` 中设置 `VECTOR_DIM` 并清空 Milvus 数据卷后重建 collection。

## 本地开发（前后端分离）

终端 1 — Milvus（若不用 Docker，请自行部署并暴露 `19530`）：

```bash
docker compose up -d etcd minio milvus
```

终端 2 — 后端：

```bash
cd backend
uv sync
export ARK_API_KEY=your_key
export MILVUS_URI=http://127.0.0.1:19530
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

终端 3 — 前端（已配置 Vite 代理到 `8000`）：

```bash
cd web
npm install
npm run dev
```

打开 **http://127.0.0.1:5173**。

## API 约定

统一 JSON：`{ "code": 0, "msg": "ok", "data": ... }`，`code != 0` 表示业务或上游错误。

主要路由：

- `POST /api/images` — 单张上传（multipart）
- `POST /api/images:batch` — 批量（`files` 或 `zip_file`），进度 `GET /api/batch-jobs/{job_id}`
- `GET /api/images` — 分页列表（`category` / `tag` / `keyword`）
- `POST /api/search/text` | `POST /api/search/image` | `POST /api/search/hybrid`
- `GET /api/admin/collection` | `GET /api/admin/entities` | `POST /api/admin/visualize` 等

## 已知限制

- 混合搜索中「仅本地文件、无公网 URL」场景请优先使用「以图搜图」；图文混合 JSON 接口使用 `image_url` 最稳妥。
- Milvus `query` 分页在大数据量下未按 `created_at` 严格排序；后续可改为游标或 `order_by`（取决于服务端版本）。
- 关键词过滤依赖 Milvus 表达式 `str_contains`；若版本不支持，可缩小 keyword 功能或改为应用层过滤。

## 许可证

按项目需要自行补充。
