# 📖 InsightHub 使用手册

面向第一次部署 InsightHub v1.1.0 的使用者。产品界面为简体中文。命令以发布用 Compose 文件为准。

相关文档：[🐳 安装指南](INSTALL.zh-CN.md) · [⚙️ 模型配置](MODELS.zh-CN.md) · [❓ 故障排查](TROUBLESHOOTING.zh-CN.md) · [🏗️ 架构说明](ARCHITECTURE.zh-CN.md) · [English](USER-GUIDE.en.md)

---

## 🐳 1. 安装与启动

### 环境要求

- Docker Engine 与 Compose v2。
- 建议至少 4 GB 内存；处理大 PDF 或图片时需要更多。
- 默认占用主机 `8080`（`WEB_PORT`）。PostgreSQL / Redis 默认只绑定 `127.0.0.1` 上的高位端口。

### 获取代码并配置

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
```

编辑 `.env`：将 `POSTGRES_PASSWORD` 设为足够长的随机值（建议十六进制，便于写入 Compose 数据库 URL）。可选设置 `INSIGHTHUB_CREDENTIALS_MASTER_KEY`；留空则应用在持久化目录生成。请备份 `app_data` 卷，否则丢失主密钥后无法解密已保存的 Provider 凭据。

### 启动

```powershell
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

Backend 入口先运行 `scripts/bootstrap_release_db.py`（必要时写入无凭据 Provider 行并把 Alembic 升到 `head`），再启动 API。**不要**对运营库单独执行 `alembic upgrade head`。Worker 等待 API 就绪。启动时自动配图默认关闭。

就绪后访问 `http://localhost:8080`。存活检查：`/health`；就绪检查：`/ready`（含数据库、Redis、schema）。

### 停止、重启与日志

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml restart
docker compose -f compose.release.yaml down
```

`down` 保留 `postgres_data`、`redis_data`、`app_data`。

> [!CAUTION]
> 删除数据需要 `--volumes`，且不可恢复。不要对运营卷使用该参数。

### 常见启动问题

| 现象 | 处理 |
|---|---|
| `8080` 被占用 | 修改 `.env` 中 `WEB_PORT` 后重建/重启 |
| Backend 一直 unhealthy | 查看 `logs backend`；确认 Postgres 健康、密码无特殊 URL 字符问题 |
| `/ready` 中 schema 为 false | 等待 bootstrap；不要对运营库手跑迁移 |
| 首次过慢 | 冷构建需下载基础镜像与依赖，属预期 |

Windows 无 Docker 的本机安装见 [INSTALL-LOCAL.zh-CN.md](INSTALL-LOCAL.zh-CN.md)，需要自行准备 PostgreSQL、Redis、Python 与 Playwright Chromium。

---

## ⚙️ 2. 首次配置

1. 打开 `http://localhost:8080`，进入 **设置 → AI 模型**。
2. 按需添加 Chat Provider 凭据（经加密 Vault，不要写进仓库或 Issue）。
3. 创建 Deployment，并绑定工作流：
   - `ANALYSIS`：资料分析（摘要、要点、Claim / Evidence）
   - `ASK_PLANNER` / `ASK_ANSWER`：问答规划与作答
   - `BRIEF`：综合学习笔记
4. （可选）配置 Embedding：在 `.env` 填写可达的 OpenAI 兼容服务地址、模型名与 Key。当前检索期望 **1024** 维向量。未配置时关键词搜索仍可用。
5. （可选）配置图像 Provider（发行代码含 MiniMax `image-01`）并核对付费额度后再启用封面流程。
6. 查看页面上的核心服务与 Worker 状态；以 Compose `ps` 和 `/ready` 为准，不要只看一次截图。

> [!TIP]
> **必需 vs 可选：** 收集、提取、知识库浏览和关键词搜索在无模型时可用。分析、问答、笔记需要对应 Chat 路由。语义检索与 AI 封面可选。「已配置」只表示保存了凭据和路由，不表示 Provider 当前在线或有额度。

![设置页：模型工作流与运行状态](assets/screenshots/settings.webp)

---

## 📖 3. 日常使用

步骤可按需跳过；依赖关系见各节「前置条件」。

### 📥 第一步：收集资料

**用途：** 把网址、文本或文件变成一条可跟踪的资料记录。  
**入口：** 主导航「收集」。

1. 选择 **URL**、**文本** 或 **文件**。
2. 填写网址、粘贴正文或选择文件（PDF、DOCX、文本 / Markdown、常见图片）。
3. 提交后在 **最近收集** 查看状态。

**预期：** 出现新记录；URL 与部分文件会进入 Worker 队列。  
**限制：** 登录墙、付费墙、反爬或不可达站点可能失败。URL 本身不是正文。

![收集](assets/screenshots/collection.webp)

公开 X/Twitter 状态走 **FxEmbed v2**；其他公开网页（含 GitHub）走 **Crawl4AI 0.9.5**，出站有 SSRF 过滤。详见[架构](ARCHITECTURE.zh-CN.md)。

提取成功后，系统**可能**排队有界关联收集：发现链接、限额选择、记录关系边、保存快照、可选统一分析。没有单独的「关联收集」页面。关系边不等于提取或分析成功。

### 第二步：查看提取状态

在最近收集或知识库卡片上查看提取是否成功、失败码或排队中。失败时可按页面提示重试或改为上传文件 / 粘贴文本。原始字节一旦写入，后续流程使用快照。

### 📚 第三步：浏览知识库

**入口：** 「知识库」。卡片显示标题、来源、时间、状态与可选封面。可按分类筛选、排序，点击进入详情。封面失败不影响提取。

![知识库](assets/screenshots/library.webp)

### 🧠 第四步：知识详情与按需分析

**前置：** 提取成功后可阅读原文与切块；AI 分析另需 `ANALYSIS` 路由。  
**入口：** 卡片进入详情。

详情提供：原始资料、提取正文、切块、按需分析（摘要、资源清单、要点、Claim / Evidence、出处）、重新分析、复制 Markdown、导出 PDF。

若显示 **部分完成**，表示系统区分了已保留内容与未通过来源依据校验的内容。

> [!WARNING]
> 引用校验不是事实核查，也不能保证模型结论正确。

![知识详情](assets/screenshots/knowledge-detail.webp)

### 🔍 第五步：检索

**前置：** 至少有已提取资料。Chat **不是**搜索前置。向量检索需要 Embedding 与索引。  
**入口：** 「搜索」。

输入关键词搜索；高级搜索可设范围、分类、模式。可查看索引状态并补建。无 Embedding 时使用全文 / trigram / 关键词。

![搜索](assets/screenshots/search.webp)

### 💬 第六步：问答

**前置：** 可检索资料 + `ASK_PLANNER` / `ASK_ANSWER`。  
**入口：** 「问答」。

新建对话、提问。回答带引用与证据片段，并可能提示 **覆盖上限**：当次检索集小于所选范围或全部知识库。对话可持久化。

> [!IMPORTANT]
> 未检索到的资料不得理解为「已经掌握」。覆盖范围是当次检索集，不是整个知识库。

![问答](assets/screenshots/ask.webp)

### 📝 第七步：综合学习笔记

**前置：** 候选集中存在符合要求的**已完成分析**；需要 `BRIEF` 路由。  
**入口：** 「笔记」。

选择日期 / 分类 / 主题与篇幅 → **预览资料** → **生成学习笔记**。可阅读历史、重新生成、复制，导出 Markdown / PDF / DOCX。生成不是多篇摘要拼接，但仍受资料与模型限制。排队任务需等待终态。

![笔记](assets/screenshots/notes.webp)

---

## 🛠️ 4. 维护与排查

| 问题 | 说明 |
|---|---|
| 模型不可用 | 检查设置中的凭据、Deployment、工作流路由与供应商额度；看 Worker 日志 |
| 提取失败 | 区分 URL 路由（FxEmbed vs Crawl4AI）、文件类型与 `CRAWL4AI_UNAVAILABLE` 等状态码 |
| 网页访问失败 | 站点策略、SSRF 拒绝、网络隔离；改用文本或文件 |
| 部分分析完成 | 查看证据校验明细；不要把未通过项当结论 |
| 向量索引未完成 | 确认 Embedding 可达且维度 1024；在搜索页补建；换模型需重新索引 |
| Worker 不可用 | `docker compose ps` 与 worker 日志；分析/提取/笔记都会排队失败 |
| 问答覆盖不足 | 缩小范围、先搜索确认资料在库中、等待索引 |
| 备份 | 同时备份 PostgreSQL 与 `app_data`（含 Vault 主密钥）；需要队列时再备份 Redis |
| 恢复 | 在隔离环境演练；恢复后检查 `/ready` 与凭据是否可解密 |
| 升级 | 见 [INSTALL.zh-CN.md](INSTALL.zh-CN.md)「从 v1.0.0 升级」；升级前备份 |

隐私：发往云端模型的内容受对方条款约束。不要把密钥贴进截图或工单。
