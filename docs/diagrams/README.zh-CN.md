# InsightHub 图表源文件

## 风格

文档图表采用 **2.5D 等轴** 科技信息图（平台、圆柱、柔和阴影、弯曲管道）。配色：青蓝表示摄入，湖绿表示处理，淡紫表示 AI，珊瑚表示输出，浅黄表示可选路径。

## 位置

| 用途 | 路径 |
|------|------|
| Mermaid 逻辑源 | `docs/diagrams/*.mmd` |
| 英文 SVG / WebP | `docs/assets/diagrams/en/*.svg`，总览另有 `architecture-overview.webp` |
| 简体中文 SVG / WebP | `docs/assets/diagrams/zh/*.svg`，总览另有 `architecture-overview.webp` |
| 生成脚本 | `scripts/render_diagrams.py` |
| SVG 图元 | `scripts/diagrams/isometric_svg.py` |

## 重新生成

在仓库根目录（CPython 3.11，无需额外 pip 包）：

```powershell
python scripts/render_diagrams.py
```

同时提交 `.mmd` 与生成的 `.svg`。面向用户的文档嵌入 SVG，不使用默认 Mermaid 方框图。

## 图表清单

- `architecture-overview` — 分层总览：Compose 运行时、URL 获取与 SSRF、提取/索引默认路径与按需分析/问答/关联收集
- `architecture` — 浏览器、API、Worker、PostgreSQL、Redis、app_data、可选 Provider
- `ingest-to-evidence` — 收集到 Claim/Evidence
- `docker-topology` — Compose 服务与卷
- `models-and-retrieval` — 全文、可选向量、Ask 引用
- `url-acquisition` — Crawl4AI 与 FxEmbed 路由
- `linked-collection` — 有界关联收集与统一分析
- `user-workflow` — 收集 → 资料库 → 搜索 / 问答 / 笔记

仅绘制源码已核实的能力。可选边在 SVG 中使用虚线。
