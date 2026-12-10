<div align="center">

# InsightHub

**Local-first AI Knowledge Workspace**

从信息收集到知识沉淀，让每一份资料成为可检索、可追溯、可复用的知识资产。

[![Release](https://img.shields.io/github/v/release/sabimonkey/InsightHub?style=flat-square)](https://github.com/sabimonkey/InsightHub/releases/tag/v1.1.0)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](docs/INSTALL.zh-CN.md)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL_17-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

**[English](README.md)** · [安装指南](docs/INSTALL.zh-CN.md) · [使用手册](docs/USER-GUIDE.zh-CN.md) · [架构说明](docs/ARCHITECTURE.zh-CN.md)

![InsightHub 知识库：卡片、分类与可选 AI 封面](docs/assets/screenshots/library.webp)

<sub>知识库主界面（简体中文）。卡片展示标题、来源、收藏时间、处理状态与可选 AI 封面。</sub>

</div>

## 💡 项目介绍

InsightHub 是**本地优先、自托管**的 AI 研究与知识管理工作台。它将网页、社交媒体内容、文本和文档等碎片化信息，转化为结构化、可检索、可追溯、可复用的知识资产。

它不是单纯的链接收藏，也不是脱离原文的 AI 问答工具，而是围绕资料获取、原文保存、按需分析、证据关联、知识检索和综合学习建立完整工作流。

一次 Docker Compose 部署即可：

1. 收集网址、粘贴文本或上传文件，并持久化原始字节。
2. 按站点类型获取公开网页正文（公开 X/Twitter 状态走 FxEmbed v2，其他公开网页走 Crawl4AI）。
3. 在知识库中浏览资料卡片，打开详情查看提取结果与可选 AI 分析。
4. 用关键词或可选混合检索找回已保存内容。
5. 基于**实际检索到的资料**进行问答，并标明覆盖范围。
6. 从已完成分析的资料生成综合学习笔记并导出。

> [!IMPORTANT]
> **Local-first 不等于完全离线。** 配置云端模型、网页获取或外部配图服务后，会发出相应的外部网络请求。数据存放在由你管理的 Docker 卷中；发往外部 Provider 的工作流输入会离开本机。

## ✨ 核心功能

| | 能力 | 说明 |
|---|---|---|
| 📥 | 多源收集 | URL、文本、文件统一入口 |
| 🔗 | 有界关联收集 | 策略限额内发现相关链接 |
| 📚 | 可视化知识库 | 卡片、分类、状态与可选封面 |
| 🧠 | 证据驱动分析 | Claim / Evidence 与来源依据校验 |
| 🔍 | 智能混合检索 | 全文 / trigram / 可选向量 |
| 💬 | 知识库问答 | 引用当次检索集并提示覆盖范围 |
| 📝 | 综合学习笔记 | 跨资料主题综合与导出 |
| 🎨 | AI 封面 | 独立队列，不进入证据链 |
| ⚙️ | 多模型路由 | ANALYSIS / ASK / BRIEF 按需配置 |

### 📥 多源资料收集

在「收集」页统一提交 URL、文本或文件，并在「最近收集」跟踪提取状态。支持 PDF、DOCX、纯文本 / Markdown 与常见图片（默认单文件上限 100 MB）。原始资料写入 `app_data`，后续分析、检索和导出都基于已保存快照。

![收集页：URL、文本、文件入口与最近收集记录](docs/assets/screenshots/collection.webp)

公开网址由服务端 `url_acquirer` 路由：

| 来源 | 引擎 | 说明 |
|---|---|---|
| 公开 X / Twitter 状态 | FxEmbed v2 | 不经过 Crawl4AI |
| 其他公开网页（含 GitHub） | Worker 内 Crawl4AI 0.9.5 | 出站经过 SSRF 过滤 |
| PDF / DOCX / 文本 / 图片 | 对应提取器 | 不走通用网页引擎 |

InsightHub **不承诺**支持所有网站，也不能绕过登录墙、付费墙或站点反爬策略。当前默认架构不是旧的静态 HTTP + Playwright 回退方案。

### 🔗 有界关联收集

URL 提取成功后，Worker 可按策略排队 `LinkedCollectionRun`：从正文发现链接、按限额选择候选、记录 `SourceRelation`、保存符合条件的快照，并**可选**对快照集做一次统一分析。没有独立前端页面。

请区分：手动发现与用户确认；有界关联收集；单篇资料分析；可选统一分析。**关系边 ≠ 提取成功 ≠ 分析成功。** 「X → GitHub → 自动分析」不是已无条件验收的默认能力。

### 📚 可视化知识库

知识库以卡片展示封面、标题、来源、收藏时间与处理状态，支持分类筛选与排序，并可进入知识详情。可选 AI 封面由独立队列生成，失败不影响提取。

![知识库卡片、分类筛选与 AI 封面](docs/assets/screenshots/library.webp)

### 🧠 证据驱动的 AI 分析

知识详情保留原始资料、文档提取、内容切块，以及按需触发的分析：核心摘要、资源清单、核心要点、Claim / Evidence、原文出处。系统可以处于「部分完成」：已保留内容与未通过来源依据校验的内容被区分对待。

![知识详情：摘要、证据校验与部分完成提示](docs/assets/screenshots/knowledge-detail.webp)

> [!WARNING]
> 引用校验提高可追溯性，**不是**独立事实核查，也不能保证模型结论正确。分析需要已配置的 Chat 工作流，不是普通搜索的必经步骤。

### 🔍 智能混合检索

搜索页提供关键词、PostgreSQL 全文、trigram，以及在配置兼容 Embedding 并完成索引后的向量 / 混合检索。高级搜索可筛选分类与范围。

![搜索页：查询、筛选、索引状态与结果](docs/assets/screenshots/search.webp)

> [!NOTE]
> 普通搜索**不调用 Chat 模型**。未配置 Embedding 时仍可关键词检索。系统不依赖独立向量数据库；向量列在 PostgreSQL / pgvector 中。

### 💬 知识库智能问答

问答基于当前检索到的资料生成带引用的回答，展示证据片段、来源和对话历史。覆盖上限提示表示：**本次实际检索集**小于所选范围或全部知识库规模。Ask 使用 `ASK_PLANNER` / `ASK_ANSWER`，与普通搜索是不同分支。

![问答页：引用、证据片段与覆盖范围提示](docs/assets/screenshots/ask.webp)

> [!IMPORTANT]
> 系统不应把未检索到的资料描述为已经掌握。覆盖范围是当次检索集，不是整个知识库。

### 📝 综合学习笔记

按日期、分类或主题预览候选资料，再基于**已完成分析**的资料生成综合笔记。支持历史阅读、重新生成、复制，以及 Markdown / PDF / DOCX 导出。

![笔记页：候选预览、生成与历史](docs/assets/screenshots/notes.webp)

### 🎨 AI 知识封面

封面是可选视觉能力：独立异步队列、与证据链隔离。发行代码包含 MiniMax `image-01` 图像 Provider；是否可用取决于你自己的凭据与额度。仓库不包含图像模型。

### ⚙️ 多模型配置与工作流路由

「设置 → AI 模型」管理 Provider、Deployment 与工作流：`ANALYSIS`、`ASK_PLANNER`、`ASK_ANSWER`、`BRIEF`，以及可选 Embedding 与图像生成。

![设置页：工作流路由与运行状态](docs/assets/screenshots/settings.webp)

> [!TIP]
> **已配置 ≠ 已验证在线可用。** 你需要自行提供 API 凭据或本地模型服务。没有任何云端模型是固定硬依赖。不要把 API Key 写入 Compose、截图或 Issue。

## 🖥️ 产品界面

以上七张截图覆盖主导航与知识详情，来自真实产品界面（简体中文）。公开前已审查：未见 API Key、Vault 密钥、本机路径或私人服务地址。画面中的收藏、问答与统计来自维护者演示库中的公开技术内容，不是性能测试结果。

## 🚀 快速开始

需要 Docker Engine 与 Compose v2。完整步骤见 [🐳 安装指南](docs/INSTALL.zh-CN.md)。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
# 将 POSTGRES_PASSWORD 改为足够长的随机值，并保管 .env
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

服务就绪后打开 <http://localhost:8080>（或 `.env` 中的 `WEB_PORT`）。收集与本地存储**不需要**先配置 AI Key。

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml down
```

> [!CAUTION]
> `down` 保留命名卷。不要轻易加 `--volumes`，否则会删除 PostgreSQL、Redis 与 `app_data` 中的本地数据。

使用顺序不必严格串行：搜索不依赖分析；问答依赖检索与 Chat 路由；笔记依赖符合条件的已完成分析。完整操作见 [📖 使用手册](docs/USER-GUIDE.zh-CN.md)。

## 🏗️ 系统架构

五个 Compose 服务：Nginx / React 前端、FastAPI Backend（容器内 `:8090`）、RQ Worker（同一 backend 镜像、不同命令）、PostgreSQL 17 + pgvector、Redis。三个命名卷：`postgres_data`、`redis_data`、`app_data`。

<p align="center">
  <a href="docs/assets/diagrams/zh/architecture-overview.webp">
    <img src="docs/assets/diagrams/zh/architecture-overview.webp" alt="InsightHub v1.1.0 架构总览（简体中文标注）" width="720">
  </a>
</p>

<p align="center"><sub>可视化概念总览（简体中文标注，1122×1402）。点击图片查看原图。精确技术关系以源码、Compose 与架构文档为准。</sub></p>

> [!NOTE]
> 上图是可视化概念总览，不是精确部署合同。阅读时请按源码理解：`WEB_PORT` 是宿主机访问 Nginx 的端口；PostgreSQL、Redis 与 Worker 均为独立 Compose 服务；SSRF 防护作用于请求验证及实际出站；普通搜索不依赖 Chat 模型；AI `AnalysisRun` 属于可选分析流程。

专项技术流程图：[部署拓扑](docs/assets/diagrams/zh/docker-topology.svg) · [资料到证据](docs/assets/diagrams/zh/ingest-to-evidence.svg) · [URL 获取](docs/assets/diagrams/zh/url-acquisition.svg) · [有界关联收集](docs/assets/diagrams/zh/linked-collection.svg) · [模型与检索](docs/assets/diagrams/zh/models-and-retrieval.svg) · [使用流程](docs/assets/diagrams/zh/user-workflow.svg)。说明见 [架构文档](docs/ARCHITECTURE.zh-CN.md)。

## 🛠️ 技术栈

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![pgvector](https://img.shields.io/badge/pgvector-0F766E?style=flat-square)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)](https://redis.io/)
[![Crawl4AI](https://img.shields.io/badge/Crawl4AI-111827?style=flat-square)](https://github.com/unclecode/crawl4ai)

发布栈为 FastAPI + React / TypeScript、Docker Compose、PostgreSQL 17 + pgvector、Redis / RQ、Crawl4AI 0.9.5 与 FxEmbed v2。Chat、Embedding 与配图在运行时按需配置，仓库不捆绑模型权重。

## ⚙️ 模型配置

| 能力 | 如何启用 | 未配置时 |
|---|---|---|
| 分析、问答、笔记 | 设置页添加 Chat Provider、Deployment，并绑定 `ANALYSIS` / `ASK_*` / `BRIEF` | 对应 AI 工作流不可用；收集与存储仍可用 |
| 语义检索 | 自行托管 OpenAI 兼容 Embedding（当前期望 1024 维），写入 `.env` | 关键词检索仍可用 |
| AI 封面 | 配置图像 Provider（发行代码含 MiniMax `image-01`），核对付费额度 | 知识库可无封面使用 |

详见 [模型说明](docs/MODELS.zh-CN.md)。

## 🛡️ 安全与隐私 · 💾 数据管理

- 原始上传、导出和加密凭据 Vault 位于 `app_data`；请与 PostgreSQL 卷一起备份。
- Provider 凭据经 UI 写入加密 Vault。
- Crawl4AI 出站受 SSRF 防护；见 [出站隔离](docs/CRAWL4AI_EGRESS_SECURITY.zh-CN.md)。
- 备份、恢复与升级：[部署说明](docs/DEPLOYMENT.zh-CN.md)。

> [!CAUTION]
> 备份时把 PostgreSQL 与 `app_data` 作为一组。丢失 `app_data` 中的凭据主密钥后，已保存的 Provider 密钥将无法解密。

## 📖 完整文档

| 主题 | 简体中文 | English |
|---|---|---|
| 🐳 Docker 安装 | [安装指南](docs/INSTALL.zh-CN.md) | [Install](docs/INSTALL.en.md) |
| 本机安装 | [本机安装](docs/INSTALL-LOCAL.zh-CN.md) | [Local install](docs/INSTALL-LOCAL.en.md) |
| 📖 使用手册 | [使用指南](docs/USER-GUIDE.zh-CN.md) | [User guide](docs/USER-GUIDE.en.md) |
| ⚙️ 模型与向量 | [模型说明](docs/MODELS.zh-CN.md) | [Models](docs/MODELS.en.md) |
| 💾 部署与备份 | [部署运维](docs/DEPLOYMENT.zh-CN.md) | [Deployment](docs/DEPLOYMENT.en.md) |
| ❓ 故障排查 | [故障排查](docs/TROUBLESHOOTING.zh-CN.md) | [Troubleshooting](docs/TROUBLESHOOTING.en.md) |
| 🏗️ 架构 | [架构说明](docs/ARCHITECTURE.zh-CN.md) | [Architecture](docs/ARCHITECTURE.en.md) |
| 📋 版本记录 | [CHANGELOG](CHANGELOG.md) | [v1.1.0 notes](docs/RELEASE-v1.1.0.md) |
| 📄 许可证 | [AGPL-3.0](LICENSE) | [Third-party](docs/THIRD-PARTY-LICENSES.md) |

## ⚠️ 已知限制

- 不能获取需登录、付费或被站点拒绝的页面。
- 关联收集有限额；关系边不保证提取或分析成功。
- 引用校验不是事实核查。
- 问答覆盖范围是当次检索集，不是整个知识库。
- 向量检索与 AI 封面需额外服务与凭据，可能产生费用。
- 当前产品界面为简体中文。

## 📄 开源许可证

InsightHub 原创代码以 [GNU AGPL-3.0-only](LICENSE) 授权。第三方组件保留各自条款，见 [THIRD-PARTY-LICENSES.md](docs/THIRD-PARTY-LICENSES.md)。
