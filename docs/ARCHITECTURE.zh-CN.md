# 架构说明（简体中文）

InsightHub 是自托管的 FastAPI + React 应用，使用 PostgreSQL（pgvector）、Redis/RQ 与本地 `app_data` 文件存储。对话、向量与配图 Provider 在运行时配置，不随仓库分发。

## 系统总览

五个 Compose 服务（Nginx 前端、FastAPI、RQ Worker、PostgreSQL 17+pgvector、Redis）与三个命名卷（`postgres_data`、`redis_data`、`app_data`）。浏览器经主机 `WEB_PORT`（默认 8080）访问 Nginx `:80`；FastAPI 监听容器内 `8090`。PostgreSQL、Redis、Worker 是 Compose 服务，不是 FastAPI 内部模块。API 经 Redis/RQ 投递任务，Worker 消费。Chat / Embedding / 配图为运行时按需配置。

<p align="center">
  <a href="assets/diagrams/zh/architecture-overview.webp">
    <img src="assets/diagrams/zh/architecture-overview.webp" alt="InsightHub v1.1.0 架构总览" width="720">
  </a>
</p>

上图为可视化概念总览（简体中文标注，原图 1122×1402），不是精确部署合同。`WEB_PORT` 表示宿主机访问 Nginx 的端口；PostgreSQL、Redis 和 Worker 均为独立 Compose 服务；SSRF 防护作用于请求验证及实际出站；普通搜索不依赖 Chat 模型；AI `AnalysisRun` 属于可选分析流程。精确关系以源码、Compose 与下文专项图为准。

模块图：[architecture.svg](assets/diagrams/zh/architecture.svg)。逻辑源：[`diagrams/*.mmd`](diagrams/README.zh-CN.md)。专项 SVG 可用 `python scripts/render_diagrams.py` 重新生成（不会改写本概念总览 WebP）。

## 资料到证据

![资料到证据流水线](assets/diagrams/zh/ingest-to-evidence.svg)

`ExtractionService` 写入 `Source`、`ExtractedDocument`、`ContentChunk`。`AnalysisRun` 将模型输出校验为引用真实 chunk ID 的 `Claim` 与 `Evidence`。配图是独立的可选队列任务。

## URL 获取（当前实现）

![URL 获取路径](assets/diagrams/zh/url-acquisition.svg)

- `url_acquirer` 将**公开 X/Twitter 状态 URL** 仅路由到固定的 **FxEmbed v2** 适配器。
- 其余公开网页（含 GitHub）在现有 RQ Worker 内使用 **Crawl4AI 0.9.5**。
- Crawl4AI/Chromium 出站经 SSRF 过滤，见 [出站隔离说明](CRAWL4AI_EGRESS_SECURITY.zh-CN.md)。
- PDF、DOCX、文本、Markdown、图片仍走各自提取器；不为这些类型再引入第二套通用网页引擎。

Windows 本机需安装锁定依赖中的 `crawl4ai==0.9.5`，并执行一次 `python -m playwright install chromium`。

## 有界关联收集

![有界关联收集](assets/diagrams/zh/linked-collection.svg)

URL 提取成功后，Worker 可排队 **有界** 的 `LinkedCollectionRun`：发现正文链接、按策略限额记录 `SourceRelation` 与快照，并可能对快照集触发 **统一** `AnalysisRun`。

手动发现 API（`OriginalSourceCandidate`、用户确认）仍独立存在。**X → GitHub → 全自动分析** 全链路未经最终端到端验收前，不得写成默认可用能力；关系边不等于提取或分析成功。

## 模型与检索

![模型与检索](assets/diagrams/zh/models-and-retrieval.svg)

搜索使用 PostgreSQL 全文与 trigram。可选外部 BGE-M3 兼容服务（1024 维）支持混合检索。Ask 每轮重新检索、校验引用，并可在持久化 final 结果前流式展示草稿。

## Docker 部署

![Docker 拓扑](assets/diagrams/zh/docker-topology.svg)

[发布用 Compose](../compose.release.yaml) 包含 Nginx 前端、API、Worker、PostgreSQL、Redis 与 `app_data` 卷。仅在配置后才会访问外部模型服务。

## M2 提取边界（已更新）

M2 在 Inbox/收集之上提取正文，不做向量或 Claim 分析。

- 文本与 Markdown 可在请求内完成；PDF、图片、DOCX 与 URL 走 RQ 队列 `insighthub`。
- **网页 URL**：`url_acquirer` → FxEmbed（X）或 Crawl4AI（其他公开网页）；不再以静态 HTTP + Playwright 回退作为默认主路径描述。
- `scripts/manage.ps1` 与根目录 `启动InsightHub.bat` 负责本机启停与诊断；`data/raw` 仅存不可变原始字节。

## M3–M7 里程碑边界

以下规则仍以代码与 `docs/RULES.md` 为准，完整条目保留在历史架构段落中：

- **M3**：`DiscoveryService`、候选确认、`SourceRelation(RESOLVES_TO)`，不自动确认搜索命中。
- **M4**：`LLMProviderConfig` / `LLMModelDeployment` / `llm_workflow_routes`；`AnalysisRun` 不覆盖；SENSITIVE 仅本机 Provider。
- **M5**：组织运行不写回 Claim 证据链。
- **M6**：混合检索与 Ask 引用边界；SENSITIVE 不上云。
- **M7**：Brief/Notes 只消费已完成分析。

Provider 与提取相关补充（ZAI、Crawl4AI 出口）见英文页 [ARCHITECTURE.en.md](ARCHITECTURE.en.md) 与 [CRAWL4AI_EGRESS_SECURITY.md](CRAWL4AI_EGRESS_SECURITY.md)。

## 冻结技术栈

Python 3.11、FastAPI、SQLAlchemy 2、Alembic、React + TypeScript + Vite、PostgreSQL 17 + pgvector、Redis + RQ、本地文件系统。v1 不引入 Elasticsearch、独立向量库或服务拆分。