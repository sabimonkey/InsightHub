# InsightHub

**从信息收集到知识沉淀，让每一份资料成为可检索、可追溯、可复用的知识资产。**

本地优先、自托管的 AI 研究与知识管理工作台。InsightHub 将网页、社交媒体内容、文本和文档等碎片化信息，转化为结构化、可检索、可追溯、可复用的知识资产。它不是单纯的链接收藏，也不是脱离原文的 AI 问答工具，而是围绕资料获取、原文保存、按需分析、证据关联、知识检索和综合学习建立完整工作流。

[English](README.md) · [安装指南](docs/INSTALL.zh-CN.md) · [使用手册](docs/USER-GUIDE.zh-CN.md) · [架构说明](docs/ARCHITECTURE.zh-CN.md)

![License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)
![Version](https://img.shields.io/badge/version-v1.1.0-0F766E.svg)
![Docker](https://img.shields.io/badge/deploy-Docker%20Compose-2496ED.svg)
![Stack](https://img.shields.io/badge/stack-FastAPI%20%7C%20React%20%7C%20PostgreSQL%20%7C%20Redis-111827.svg)

![InsightHub 知识库：卡片、分类与 AI 封面](docs/assets/screenshots/library.webp)

<p align="center"><sub>知识库主界面（界面语言为简体中文）。卡片展示标题、来源、收藏时间、处理状态与可选 AI 封面。</sub></p>

## 项目介绍

InsightHub 面向需要长期保存和复用研究资料的个人与小团队。一次部署即可在本机或自有服务器上：

1. 从网址、粘贴文本或上传文件收集资料，并持久化原始字节。
2. 按站点类型获取公开网页正文（X/Twitter 走 FxEmbed v2，其他公开网页走 Crawl4AI）。
3. 在知识库中浏览资料卡片，打开详情查看提取结果与可选 AI 分析。
4. 用关键词或可选混合检索找回已保存内容。
5. 基于实际检索到的资料进行问答，并标明覆盖范围。
6. 从已完成分析的资料生成综合学习笔记并导出。

**Local-first 不等于完全离线。** 配置云端模型、网页获取或外部配图服务后，会发出相应的外部网络请求。数据存放在由你管理的 Docker 卷中，但发往外部 Provider 的工作流输入会离开本机。

## 项目价值

1. **从单一链接扩展到关联知识。** 保存原文快照；在策略与限额允许时，可从根资料发现相关链接并记录来源关系。
2. **从普通 AI 摘要转向证据驱动的结构化分析。** 分析产出摘要、要点、Claim / Evidence，并做来源依据校验；未通过校验的内容不会被当成已确认结论。
3. **从碎片化收藏转向可视化知识管理。** 知识库以卡片呈现标题、来源、时间和状态，可选 AI 封面只服务视觉，不参与证据链。
4. **从被动存储转向主动检索和问答。** 普通搜索使用 PostgreSQL 全文与 trigram，不强制调用 Chat 模型。
5. **从单篇阅读转向跨资料综合学习。** 笔记工作流按条件预览候选资料，再对符合要求的已分析资料做主题综合。
6. **本地优先、自主部署、灵活的模型配置。** 五个 Compose 服务即可运行；Chat、Embedding、配图均按需配置，仓库不捆绑模型权重。

## 核心功能

### 多源资料收集

在「收集」页统一提交 URL、文本或文件，并在「最近收集」跟踪提取状态。支持的文件类型包括 PDF、DOCX、纯文本 / Markdown 与常见图片；单文件上限见运行配置（默认 100 MB）。原始资料写入 `app_data`，后续分析、检索和导出都基于已保存快照，而不是对外部页面的实时抓取。

![收集页：URL / 文本 / 文件入口与最近收集](docs/assets/screenshots/collection.webp)

### 智能 URL 获取

提交公开网址后，由服务端 `url_acquirer` 路由：

| 来源 | 引擎 | 说明 |
|---|---|---|
| 公开 X / Twitter 状态 | FxEmbed v2 | 不经过 Crawl4AI |
| 其他公开网页（含 GitHub） | Worker 内 Crawl4AI 0.9.5 | 出站经过 SSRF 过滤 |
| PDF / DOCX / 文本 / 图片 | 对应提取器 | 不走通用网页引擎 |

InsightHub **不承诺**支持所有网站，也不能绕过登录墙、付费墙或站点反爬策略。当前默认架构不是旧的静态 HTTP + Playwright 回退方案。

### 有界关联收集

这是区别于简单收藏夹的能力，但不是无限爬站。URL 提取成功后，Worker 可按策略排队 `LinkedCollectionRun`：从正文发现链接、按限额选择候选、记录 `SourceRelation`、保存符合条件的快照，并**可选**对快照集做一次统一分析。

请区分四个阶段：手动发现与用户确认；有界关联收集；单篇资料分析；可选统一分析。**关系边 ≠ 提取成功 ≠ 分析成功。** 不得将「X → GitHub → 自动分析」理解为已无条件通过端到端验收的默认能力。关联收集没有独立前端页面，结果体现在资料关系与后续分析中。

### 可视化知识库

知识库以卡片展示资料封面、标题、来源、收藏时间与处理状态，支持分类筛选与排序，并可进入知识详情。可选 AI 封面由独立队列生成，失败不影响提取。

![知识库卡片与分类](docs/assets/screenshots/library.webp)

### 证据驱动的 AI 分析

知识详情保留原始资料、文档提取、内容切块，以及按需触发的分析：核心摘要、资源清单、核心要点、Claim / Evidence、原文出处。系统会做来源依据校验，并可以处于「部分完成」：已保留内容与未通过校验的内容被区分对待。

引用校验提高可追溯性，**不是**独立事实核查，也不能保证模型结论正确。分析需要已配置的 Chat 工作流，不是普通搜索的必经步骤。详情页支持重新分析、复制 Markdown 与导出 PDF。

![知识详情：摘要、证据与部分完成提示](docs/assets/screenshots/knowledge-detail.webp)

### 智能混合检索

搜索页提供关键词检索、PostgreSQL 全文检索、trigram，以及在配置兼容 Embedding 服务并完成索引后的向量 / 混合检索。高级搜索可筛选分类与范围，并可查看索引状态、补建索引。

**普通搜索不调用 Chat 模型。** 未配置 Embedding 时仍可关键词检索。系统不依赖独立向量数据库；向量列在 PostgreSQL / pgvector 中。

![搜索页：查询、筛选与结果](docs/assets/screenshots/search.webp)

### 知识库智能问答

问答基于当前检索到的资料生成带引用的回答，展示证据片段、来源和对话历史，并可持久化。截图中的覆盖上限提示表示：**本次实际检索集**小于所选范围或全部知识库规模。系统不应把未检索到的资料描述为已经掌握。

Ask 使用 `ASK_PLANNER` / `ASK_ANSWER` 路由，与普通搜索是不同分支。

![问答：引用、证据与覆盖范围](docs/assets/screenshots/ask.webp)

### 综合学习笔记

按日期、分类或主题预览候选资料，再基于**已完成分析**的资料生成综合笔记（本期重点、主题归纳、来源观点与关键事实区分）。支持历史阅读、重新生成、复制，以及 Markdown / PDF / DOCX 导出。笔记不是多篇摘要的简单拼接，但仍受所选资料、分析完成度与模型路由限制。

![笔记：候选预览、生成与历史](docs/assets/screenshots/notes.webp)

### AI 知识封面

封面是可选视觉能力：独立异步队列、与证据链隔离。发行代码包含 MiniMax `image-01` 图像 Provider；是否可用取决于你自己的凭据与额度。仓库不包含图像模型，也不把封面当作分析前置条件。

### 多模型配置与工作流路由

「设置 → AI 模型」管理 Provider、Deployment 与工作流：`ANALYSIS`、`ASK_PLANNER`、`ASK_ANSWER`、`BRIEF`，以及可选 Embedding 与图像生成。页面同时显示系统与 Worker 状态。

**已配置 ≠ 已验证在线可用。** 你需要自行提供 API 凭据或本地模型服务。没有任何云端模型是固定硬依赖。

![设置：模型部署、工作流与运行状态](docs/assets/screenshots/settings.webp)

## 产品界面

以上七张截图覆盖主导航与知识详情，来自真实产品界面（简体中文）。公开前已审查：未见 API Key、Vault 密钥、本机路径或私人服务地址。画面中的收藏、问答与统计来自维护者演示库中的公开技术内容，**不是**对任何第三方账号的背书，也不是性能测试结果。

## 快速启动

需要 Docker Engine 与 Compose v2。详细步骤见 [安装指南](docs/INSTALL.zh-CN.md)。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
# 将 POSTGRES_PASSWORD 改为足够长的随机值，并保管 .env
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

服务就绪后打开 <http://localhost:8080>（或 `.env` 中的 `WEB_PORT`）。首次构建会下载镜像，耗时取决于网络与硬件。收集与本地存储**不需要**先配置 AI Key。

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml down
```

`down` 保留命名卷。不要轻易加 `--volumes`。

## 使用流程

1. **收集资料** → 2. **查看提取状态** → 3. **浏览知识库** → 4. **按需打开详情并分析** → 5. **搜索** → 6. **问答** → 7. **生成笔记**。

这些步骤不必严格串行。搜索不依赖分析；问答依赖检索与 Chat 路由；笔记依赖符合条件的已完成分析。封面、Embedding、关联收集均为可选。完整操作见 [使用手册](docs/USER-GUIDE.zh-CN.md)。

## 系统架构

五个 Compose 服务：Nginx / React 前端、FastAPI Backend（容器内 `:8090`）、RQ Worker（同一 backend 镜像、不同命令）、PostgreSQL 17 + pgvector、Redis。三个命名卷：`postgres_data`、`redis_data`、`app_data`。浏览器经主机 `WEB_PORT`（默认 8080）访问 Nginx。

![InsightHub v1.1.0 架构总览](docs/assets/diagrams/zh/architecture-overview.svg)

总览图由矢量源渲染（同时提供 [WebP](docs/assets/diagrams/zh/architecture-overview.webp)）。专项图： [部署拓扑](docs/assets/diagrams/zh/docker-topology.svg) · [资料到证据](docs/assets/diagrams/zh/ingest-to-evidence.svg) · [URL 获取](docs/assets/diagrams/zh/url-acquisition.svg) · [有界关联收集](docs/assets/diagrams/zh/linked-collection.svg) · [模型与检索](docs/assets/diagrams/zh/models-and-retrieval.svg) · [使用流程](docs/assets/diagrams/zh/user-workflow.svg)。说明见 [架构文档](docs/ARCHITECTURE.zh-CN.md)。

概念路径：`资料输入 → Source + 原始资料 → ExtractionService → ExtractedDocument → ContentChunk →（知识库 / 检索）`；`AnalysisRun → Claim / Evidence` 为按需分支。学习笔记依赖符合要求的已完成分析。AI 封面独立于证据链。

## 模型配置

| 能力 | 如何启用 | 未配置时 |
|---|---|---|
| 分析、问答、笔记 | 设置页添加 Chat Provider、Deployment，并绑定 `ANALYSIS` / `ASK_*` / `BRIEF` | 对应 AI 工作流不可用；收集与存储仍可用 |
| 语义检索 | 自行托管 OpenAI 兼容 Embedding（当前期望 1024 维，常用 BGE-M3），写入 `.env` | 关键词检索仍可用 |
| AI 封面 | 配置图像 Provider（发行代码含 MiniMax `image-01`），核对付费额度 | 知识库可无封面使用 |

切勿把 API Key 写入 Compose、截图或 Issue。详见 [模型说明](docs/MODELS.zh-CN.md)。

## 安全与数据管理

- 原始上传、导出和加密凭据 Vault 位于 `app_data`；请与 PostgreSQL 卷一起备份。
- Provider 凭据经 UI 写入加密 Vault，不要放进 `.env` 当长期密钥库（Embedding 连接参数除外，见模型文档）。
- Crawl4AI 出站受 SSRF 防护；见 [出站隔离](docs/CRAWL4AI_EGRESS_SECURITY.zh-CN.md)。
- 备份、恢复与升级： [部署说明](docs/DEPLOYMENT.zh-CN.md)。

## 完整文档

| 主题 | 简体中文 | English |
|---|---|---|
| Docker 安装 | [安装指南](docs/INSTALL.zh-CN.md) | [Install](docs/INSTALL.en.md) |
| 本机安装 | [本机安装](docs/INSTALL-LOCAL.zh-CN.md) | [Local install](docs/INSTALL-LOCAL.en.md) |
| 使用手册 | [使用指南](docs/USER-GUIDE.zh-CN.md) | [User guide](docs/USER-GUIDE.en.md) |
| 模型与向量 | [模型说明](docs/MODELS.zh-CN.md) | [Models](docs/MODELS.en.md) |
| 部署与备份 | [部署运维](docs/DEPLOYMENT.zh-CN.md) | [Deployment](docs/DEPLOYMENT.en.md) |
| 故障排查 | [故障排查](docs/TROUBLESHOOTING.zh-CN.md) | [Troubleshooting](docs/TROUBLESHOOTING.en.md) |
| 架构 | [架构说明](docs/ARCHITECTURE.zh-CN.md) | [Architecture](docs/ARCHITECTURE.en.md) |
| 快速开始 | [快速开始](docs/QUICKSTART.zh-CN.md) | [Quickstart](docs/QUICKSTART.en.md) |
| 发布说明 | [v1.1.0](docs/RELEASE-v1.1.0.zh-CN.md) | [v1.1.0](docs/RELEASE-v1.1.0.md) |
| 许可证 | [AGPL-3.0](LICENSE) | [Third-party](docs/THIRD-PARTY-LICENSES.md) |

## 已知限制

- 不能获取需登录、付费或被站点拒绝的页面。
- 关联收集有限额；关系边不保证提取或分析成功。
- 引用校验不是事实核查。
- 问答覆盖范围是当次检索集，不是整个知识库。
- 向量检索与 AI 封面需额外服务与凭据，可能产生费用。
- 当前产品界面为简体中文；英文文档引用中文截图仅用于展示布局。

## 许可证

InsightHub 原创代码以 [GNU AGPL-3.0-only](LICENSE) 授权。第三方组件保留各自条款，见 [THIRD-PARTY-LICENSES.md](docs/THIRD-PARTY-LICENSES.md)。
