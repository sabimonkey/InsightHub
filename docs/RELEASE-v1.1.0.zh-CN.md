# InsightHub v1.1.0

InsightHub 是本地优先、自托管的 AI 研究与知识管理工作台：把网页、社交内容、文本和文档变成可检索、可追溯、可复用的知识资产。

本版本是面向使用者的正式公开快照。仓库为干净的初始发布历史，不包含内部开发记录或运营数据。

## 此版本提供的能力

- **多源收集：** URL、粘贴文本、文件上传；最近收集与提取状态；原始资料持久化。
- **URL 获取：** 公开 X/Twitter 状态使用 FxEmbed v2；其他公开网页（含 GitHub）使用 Worker 内 Crawl4AI 0.9.5，出站受 SSRF 防护。
- **有界关联收集：** 按策略与限额发现相关链接、记录关系与快照，并可选择统一分析。关系边、提取与分析是不同阶段。
- **可视化知识库：** 卡片、分类、状态与可选 AI 封面。
- **证据驱动分析：** 摘要、要点、Claim / Evidence、出处追溯与来源依据校验；支持部分完成。引用校验不是事实核查。
- **混合检索：** PostgreSQL 全文与 trigram；可选向量 / 混合检索。普通搜索不调用 Chat。
- **知识库问答：** 基于当次检索集作答，展示引用与覆盖范围。
- **综合学习笔记：** 预览候选资料后生成，导出 Markdown / PDF / DOCX。
- **模型与工作流：** `ANALYSIS`、`ASK_PLANNER`、`ASK_ANSWER`、`BRIEF` 以及可选 Embedding 与配图。凭据由用户自行提供。
- **Docker Compose 安装：** 五个服务、三个命名卷。见 [安装指南](INSTALL.zh-CN.md) 与 [使用手册](USER-GUIDE.zh-CN.md)。

## 已知限制

- 无法保证获取所有网站，也不能绕过登录或付费墙。
- 关联收集有限额，且未经「X → GitHub → 无条件自动分析」的端到端默认验收。
- Local-first 不等于完全离线。
- 当前界面为简体中文。

升级前请备份 PostgreSQL 与 `app_data`。另见 [CHANGELOG.md](../CHANGELOG.md) 与 [English notes](RELEASE-v1.1.0.md)。
