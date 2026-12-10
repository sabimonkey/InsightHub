# 快速开始

服务健康后打开网页。Docker Compose 默认 UI 为 `http://localhost:8080`（`WEB_PORT`）。Windows 本机开发通常通过 `scripts\start.ps1` 使用 `http://127.0.0.1:5174`。

## 1. 依赖

1. **Docker Engine**（或 Docker Desktop）提供 PostgreSQL 与 Redis，或直接使用发布用 Compose。
2. **可选 BGE-M3 Embedding 服务**，需提供可达的 OpenAI 兼容 `/v1/embeddings`。**首次启动不是必要条件**；未配置时关键词搜索仍可用。

本仓库不分发模型权重。请在 `.env` 中用 `GENERIC_EMBEDDING_BASE_URL` 等项指向运营者自行托管的服务。见 [MODELS.zh-CN.md](MODELS.zh-CN.md)。

## 2. 云端 API Key（可选）

资料分析、问答和学习笔记需要在「设置 → AI 模型」配置 Chat Provider、Deployment 与工作流路由。凭据保存在加密 Vault 中，不要写入 Git。

ZAI 端点示例（本文不包含密钥）：

```text
ZAI_BASE_URL=https://open.bigmodel.cn/api/paas/v4
```

在 Settings 中修改之前，数据库中的路由仍然有效。云端失败不会自动改走本地模型。

## 3. 启动 InsightHub

**发布 Compose**（仓库根目录）：

```powershell
copy .env.docker.example .env
docker compose -f compose.release.yaml up -d --build
```

**Windows 本机开发：**

```powershell
# 创建 .venv，安装 backend/requirements-release.lock，在 frontend 执行 npm ci
# 将 .env.local.example 复制为 .env 并设置 POSTGRES_PASSWORD / DATABASE_URL
.\scripts\start.ps1
```

需要 Python 3.11。未使用 `.venv` 时请设置 `INSIGHTHUB_PYTHON`。

## 4. 健康检查

```powershell
python -c "import httpx; print(httpx.get('http://127.0.0.1:8090/health').text); print(httpx.get('http://127.0.0.1:8090/ready').text)"
```

若端口与安装指南不同，请使用实际 API 端口。

## 5. 边界

- 无模型 Key 也可收集资料并本地保存。
- 公开 X/Twitter 状态走 FxEmbed v2；其他公开 URL 在 Worker 内使用 Crawl4AI 0.9.5（本机需 `python -m playwright install chromium`）。
- 有界关联收集**不保证** X → GitHub → 分析全链路成功。
- MiniMax 配图为可选付费能力。
