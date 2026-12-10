# 开发说明

## 环境要求

- CPython 3.11.16 x64（发布依赖锁按此运行时校验）。
- Node.js 22 与 npm。
- PostgreSQL 17 + pgvector 与 Redis 7，可来自开发 Compose、发布 Compose 或其他隔离实例。

## 环境配置

按需将 `.env.local.example` 复制为 `.env`，设置强随机 `POSTGRES_PASSWORD` 及匹配的 `DATABASE_URL`。不要将 `.env` 提交到 Git。

在仓库根目录安装锁定依赖：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-release.lock
.\.venv\Scripts\python.exe -m playwright install chromium
Push-Location frontend
npm ci
Pop-Location
```

`scripts\start.ps1` 启动本机栈；`scripts\stop.ps1` 停止由项目托管的进程。默认界面：`http://127.0.0.1:5174`。未使用 `.venv` 时设置 `INSIGHTHUB_PYTHON`。

## 测试

后端 pytest **必须**提供 `TEST_DATABASE_URL`，且数据库名以 `_test` 结尾。测试不会使用 `.env` 中的运营库 `DATABASE_URL`。

```powershell
docker compose -p insighthub_pytest -f compose.test.yaml up -d --wait
$env:TEST_DATABASE_URL = "postgresql+psycopg://insighthub_test:pytest-only-not-a-secret@127.0.0.1:25432/insighthub_test"
$env:TEST_REDIS_URL = "redis://127.0.0.1:26379/0"
$env:INSIGHTHUB_REQUIRE_TEST_DATABASE = "1"
Set-Location backend
python -m pytest -q
```

不要把用户 Docker 卷挂到 `compose.test.yaml`。测试不会回退到 `.env` 的 `DATABASE_URL`，也不会使用 6380 上的运营 Redis。

## 可选向量服务

BGE-M3 为可选能力。仅在自行运行 Embedding 进程时设置 `BGE_M3_PYTHON` 与 `BGE_M3_SERVER_SCRIPT`。未配置时关键词搜索仍可用。
