#!/usr/bin/env python3
"""Render InsightHub isometric architecture SVGs from deterministic layouts."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "diagrams"))

from isometric_svg import (  # noqa: E402
    Node,
    draw_cylinder,
    draw_module,
    draw_pipe,
    node_anchor,
    wrap_svg,
)

OUT = ROOT / "docs" / "assets" / "diagrams"
CX, CY, S = 120.0, 520.0, 20.0


TEXT = {
    "architecture": {
        "en": {
            "browser": ("Browser", "React pages"),
            "frontend": ("Nginx frontend", "static UI"),
            "api": ("FastAPI API", "REST + jobs"),
            "worker": ("RQ worker", "async tasks"),
            "pg": ("PostgreSQL", "pgvector"),
            "redis": ("Redis", "RQ queue"),
            "files": ("app_data", "files & vault"),
            "models": ("External providers", "chat / embed / image"),
        },
        "zh": {
            "browser": ("浏览器", "React 页面"),
            "frontend": ("Nginx 前端", "静态 UI"),
            "api": ("FastAPI API", "REST 与任务"),
            "worker": ("RQ Worker", "异步任务"),
            "pg": ("PostgreSQL", "pgvector"),
            "redis": ("Redis", "RQ 队列"),
            "files": ("app_data", "文件与 Vault"),
            "models": ("外部 Provider", "对话 / 向量 / 配图"),
        },
    },
    "ingest": {
        "en": {
            "input": ("URL / text / file", "Collection"),
            "source": ("Source + bytes", "immutable raw"),
            "extract": ("ExtractionService", "routing"),
            "doc": ("ExtractedDocument", "provenance"),
            "chunks": ("ContentChunks", "search corpus"),
            "analysis": ("AnalysisRun", "RQ job"),
            "result": ("Claims & Evidence", "validated"),
            "library": ("Library / Search / Ask", "downstream"),
            "cover": ("Cover job", "optional MiniMax"),
        },
        "zh": {
            "input": ("网址 / 文本 / 文件", "收集"),
            "source": ("Source + 原始字节", "raw 不可变"),
            "extract": ("ExtractionService", "分发路由"),
            "doc": ("ExtractedDocument", "来源信息"),
            "chunks": ("ContentChunks", "检索语料"),
            "analysis": ("AnalysisRun", "RQ 任务"),
            "result": ("Claim 与 Evidence", "校验入库"),
            "library": ("资料库 / 搜索 / 问答", "下游"),
            "cover": ("配图任务", "可选 MiniMax"),
        },
    },
    "docker": {
        "en": {
            "user": ("Browser", "HTTP WEB_PORT"),
            "nginx": ("Frontend", "Nginx"),
            "backend": ("FastAPI", "/api proxy"),
            "worker": ("Worker", "RQ consumer"),
            "redis": ("Redis", "queue"),
            "pg": ("PostgreSQL", "pgvector"),
            "appdata": ("app_data volume", "persistent"),
            "external": ("Optional APIs", "when configured"),
        },
        "zh": {
            "user": ("浏览器", "HTTP WEB_PORT"),
            "nginx": ("前端", "Nginx"),
            "backend": ("FastAPI", "/api 代理"),
            "worker": ("Worker", "RQ 消费者"),
            "redis": ("Redis", "队列"),
            "pg": ("PostgreSQL", "pgvector"),
            "appdata": ("app_data 卷", "持久化"),
            "external": ("可选 API", "已配置时"),
        },
    },
    "retrieval": {
        "en": {
            "chunks": ("ContentChunks", "per source"),
            "embed": ("Embedding provider", "optional BGE-M3"),
            "vector": ("vector(1024)", "profile scoped"),
            "fts": ("FTS + trigram", "PostgreSQL"),
            "query": ("Search / Ask", "user query"),
            "retrieve": ("Hybrid retrieve", "bounded set"),
            "chat": ("Chat deployment", "Ask answer"),
            "answer": ("Citations", "validated"),
        },
        "zh": {
            "chunks": ("ContentChunks", "按资料"),
            "embed": ("Embedding Provider", "可选 BGE-M3"),
            "vector": ("vector(1024)", "按 Profile"),
            "fts": ("全文 + trigram", "PostgreSQL"),
            "query": ("搜索 / 问答", "用户查询"),
            "retrieve": ("混合检索", "有界结果"),
            "chat": ("Chat Deployment", "问答生成"),
            "answer": ("引用校验", "可追溯"),
        },
    },
    "url_acquisition": {
        "en": {
            "url": ("Submitted URL", "Collection"),
            "route": ("url_acquirer", "classify host"),
            "x": ("FxEmbed v2", "X / Twitter"),
            "crawl": ("Crawl4AI 0.9.5", "web + GitHub"),
            "egress": ("Egress filter", "SSRF guard"),
            "payload": ("AcquisitionPayload", "markdown body"),
        },
        "zh": {
            "url": ("提交的 URL", "收集页"),
            "route": ("url_acquirer", "识别站点"),
            "x": ("FxEmbed v2", "X / Twitter"),
            "crawl": ("Crawl4AI 0.9.5", "网页与 GitHub"),
            "egress": ("出口过滤", "SSRF 防护"),
            "payload": ("AcquisitionPayload", "正文 Markdown"),
        },
    },
    "user_workflow": {
        "en": {
            "settings": ("Settings", "optional AI routes"),
            "collect": ("Collection", "URL / text / file"),
            "status": ("Recent items", "extraction status"),
            "library": ("Knowledge library", "source details"),
            "analysis": ("AI analysis", "claims + evidence"),
            "search": ("Search", "keyword / hybrid"),
            "ask": ("Ask", "citations + coverage"),
            "notes": ("Notes", "preview then generate"),
            "cover": ("Cover job", "optional MiniMax"),
        },
        "zh": {
            "settings": ("设置", "可选 AI 路由"),
            "collect": ("收集", "网址 / 文本 / 文件"),
            "status": ("最近收集", "提取状态"),
            "library": ("知识库", "资料详情"),
            "analysis": ("AI 分析", "Claim 与证据"),
            "search": ("搜索", "关键词 / 混合"),
            "ask": ("问答", "引用与覆盖范围"),
            "notes": ("笔记", "预览后生成"),
            "cover": ("配图任务", "可选 MiniMax"),
        },
    },
    "linked_collection": {
        "en": {
            "extract_ok": ("URL extracted", "success"),
            "run": ("LinkedCollectionRun", "bounded job"),
            "discover": ("Link discovery", "in-body URLs"),
            "candidates": ("Candidates", "policy + limits"),
            "relations": ("SourceRelation", "edges only"),
            "snapshot": ("Source snapshots", "content hash"),
            "unified": ("Unified analysis", "single run"),
        },
        "zh": {
            "extract_ok": ("URL 提取成功", ""),
            "run": ("LinkedCollectionRun", "有界任务"),
            "discover": ("链接发现", "正文内 URL"),
            "candidates": ("候选决策", "策略与限额"),
            "relations": ("SourceRelation", "关系边"),
            "snapshot": ("来源快照", "内容哈希"),
            "unified": ("统一分析", "单次 AnalysisRun"),
        },
    },
}


def _n(key: str, ix: float, iy: float, palette: str, kind: str, labels: dict, w: float = 1.15) -> Node:
    title, sub = labels[key]
    return Node(ix=ix, iy=iy, label=title, sub=sub, palette=palette, kind=kind, w=w)


def render_architecture(lang: str) -> str:
    t = TEXT["architecture"][lang]
    nodes = [
        _n("browser", 0.0, 0.0, "cyan", "module", t, 1.0),
        _n("frontend", 2.2, 0.0, "cyan", "module", t),
        _n("api", 4.6, 0.0, "teal", "module", t),
        _n("worker", 4.6, 1.35, "teal", "module", t),
        Node(ix=7.2, iy=0.2, label=t["pg"][0], sub=t["pg"][1], palette="cyan", kind="db", w=1.3, h=0.7),
        Node(ix=7.2, iy=1.35, label=t["redis"][0], sub=t["redis"][1], palette="cyan", kind="db", w=1.15, h=0.65),
        Node(ix=9.5, iy=0.75, label=t["files"][0], sub=t["files"][1], palette="teal", kind="db", w=1.2, h=0.65),
        _n("models", 4.6, -1.35, "lavender", "module", t, 1.35),
    ]
    parts: list[str] = []
    for n in nodes:
        if n.kind == "db":
            parts.append(draw_cylinder(CX, CY, n, S))
        else:
            parts.append(draw_module(CX, CY, n, S))
    pipes = [(0, 1), (1, 2), (2, 3), (2, 4), (2, 5), (3, 4), (3, 5), (3, 6), (2, 7), (3, 7)]
    for a, b in pipes:
        dashed = nodes[b].palette == "lavender" or nodes[a].palette == "lavender"
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=dashed))
    title = "InsightHub system architecture" if lang == "en" else "InsightHub 系统架构"
    return wrap_svg(1120, 640, "\n".join(parts), title)


def render_ingest(lang: str) -> str:
    t = TEXT["ingest"][lang]
    nodes = [
        _n("input", 0.0, 0.0, "cyan", "module", t),
        _n("source", 1.8, 0.0, "cyan", "module", t),
        _n("extract", 3.6, 0.0, "teal", "module", t),
        _n("doc", 5.4, 0.0, "teal", "module", t),
        _n("chunks", 7.2, 0.0, "teal", "module", t),
        _n("analysis", 9.0, 0.0, "lavender", "module", t),
        _n("result", 10.8, 0.0, "lavender", "module", t, w=1.25),
        _n("library", 10.8, 1.4, "coral", "module", t),
        _n("cover", 3.6, 1.35, "yellow", "module", t),
    ]
    parts = [draw_module(CX, CY, n, S) for n in nodes]
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 4), (4, 7)]:
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S)))
    for a, b in [(4, 5), (5, 6), (6, 7), (1, 8)]:
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=True))
    title = "Source to evidence pipeline" if lang == "en" else "资料到证据流水线"
    return wrap_svg(1280, 620, "\n".join(parts), title)


def render_docker(lang: str) -> str:
    t = TEXT["docker"][lang]
    nodes = [
        _n("user", 0.0, 0.0, "cyan", "module", t, 1.0),
        _n("nginx", 1.9, 0.0, "cyan", "module", t),
        _n("backend", 3.9, 0.0, "teal", "module", t),
        _n("worker", 3.9, 1.35, "teal", "module", t),
        Node(ix=6.1, iy=1.35, label=t["redis"][0], sub=t["redis"][1], palette="cyan", kind="db", w=1.1, h=0.62),
        Node(ix=6.1, iy=0.0, label=t["pg"][0], sub=t["pg"][1], palette="cyan", kind="db", w=1.25, h=0.68),
        Node(ix=8.4, iy=0.65, label=t["appdata"][0], sub=t["appdata"][1], palette="teal", kind="db", w=1.25, h=0.65),
        _n("external", 3.9, -1.35, "lavender", "module", t, 1.3),
    ]
    parts: list[str] = []
    for n in nodes:
        parts.append(draw_cylinder(CX, CY, n, S) if n.kind == "db" else draw_module(CX, CY, n, S))
    for a, b in [(0, 1), (1, 2), (2, 3), (2, 4), (3, 4), (2, 5), (3, 5), (2, 6), (3, 6), (2, 7), (3, 7)]:
        dashed = nodes[b].palette == "lavender"
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=dashed))
    title = "Docker Compose topology" if lang == "en" else "Docker Compose 拓扑"
    return wrap_svg(1120, 620, "\n".join(parts), title)


def render_retrieval(lang: str) -> str:
    t = TEXT["retrieval"][lang]
    nodes = [
        _n("chunks", 0.0, 0.0, "teal", "module", t),
        _n("embed", 2.0, -1.2, "lavender", "module", t),
        Node(ix=4.2, iy=-1.2, label=t["vector"][0], sub=t["vector"][1], palette="cyan", kind="db", w=1.15, h=0.62),
        Node(ix=2.0, iy=1.2, label=t["fts"][0], sub=t["fts"][1], palette="cyan", kind="db", w=1.2, h=0.62),
        _n("query", 0.0, 2.4, "cyan", "module", t),
        _n("retrieve", 4.0, 2.4, "teal", "module", t),
        _n("chat", 6.2, 2.4, "lavender", "module", t),
        _n("answer", 8.4, 2.4, "coral", "module", t),
    ]
    parts: list[str] = []
    for n in nodes:
        parts.append(draw_cylinder(CX, CY, n, S) if n.kind == "db" else draw_module(CX, CY, n, S))
    edges = [(0, 1), (1, 2), (0, 3), (4, 5), (2, 5), (3, 5), (5, 6), (6, 7)]
    for a, b in edges:
        dashed = nodes[b].palette == "lavender" or nodes[a].palette == "lavender"
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=dashed))
    title = "Models and retrieval" if lang == "en" else "模型与检索"
    return wrap_svg(1100, 680, "\n".join(parts), title)


def render_url_acquisition(lang: str) -> str:
    t = TEXT["url_acquisition"][lang]
    nodes = [
        _n("url", 0.0, 0.0, "cyan", "module", t),
        _n("route", 2.1, 0.0, "teal", "module", t),
        _n("x", 4.2, -1.25, "lavender", "module", t),
        _n("crawl", 4.2, 1.25, "teal", "module", t),
        _n("egress", 6.4, 1.25, "yellow", "module", t),
        _n("payload", 8.5, 0.0, "coral", "module", t),
    ]
    parts = [draw_module(CX, CY, n, S) for n in nodes]
    for a, b in [(0, 1), (1, 2), (1, 3), (3, 4), (4, 5), (2, 5)]:
        dashed = b == 2
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=dashed))
    title = "URL acquisition paths" if lang == "en" else "URL 获取路径"
    return wrap_svg(1080, 600, "\n".join(parts), title)


def render_linked(lang: str) -> str:
    t = TEXT["linked_collection"][lang]
    nodes = [
        _n("extract_ok", 0.0, 0.0, "cyan", "module", t),
        _n("run", 2.0, 0.0, "teal", "module", t),
        _n("discover", 4.0, 0.0, "teal", "module", t),
        _n("candidates", 6.0, 0.0, "yellow", "module", t),
        _n("relations", 6.0, 1.35, "teal", "module", t),
        _n("snapshot", 8.0, 0.65, "lavender", "module", t, w=1.2),
        _n("unified", 10.0, 0.65, "lavender", "module", t, w=1.2),
    ]
    parts = [draw_module(CX, CY, n, S) for n in nodes]
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 5), (3, 4), (4, 5), (5, 6)]:
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S)))
    title = "Bounded linked collection" if lang == "en" else "有界关联收集"
    return wrap_svg(1200, 600, "\n".join(parts), title)


def render_user_workflow(lang: str) -> str:
    t = TEXT["user_workflow"][lang]
    nodes = [
        _n("settings", 0.0, 0.0, "lavender", "module", t),
        _n("collect", 2.1, 0.0, "cyan", "module", t),
        _n("status", 4.2, 0.0, "cyan", "module", t),
        _n("library", 6.3, 0.0, "teal", "module", t),
        _n("analysis", 8.4, 0.0, "lavender", "module", t),
        _n("search", 6.3, 1.5, "teal", "module", t),
        _n("ask", 8.4, 1.5, "coral", "module", t),
        _n("notes", 10.5, 0.75, "coral", "module", t),
        _n("cover", 4.2, 1.5, "yellow", "module", t),
    ]
    parts = [draw_module(CX, CY, n, S) for n in nodes]
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 4), (3, 5), (5, 6), (4, 5), (3, 7), (2, 8)]:
        dashed = nodes[b].palette == "yellow" or nodes[a].palette == "lavender" and b == 0
        parts.append(draw_pipe(node_anchor(CX, CY, nodes[a], S), node_anchor(CX, CY, nodes[b], S), dashed=nodes[b].palette == "yellow"))
    title = "From collection to knowledge" if lang == "en" else "从收集到知识"
    return wrap_svg(1280, 640, "\n".join(parts), title)


def _overview_cluster(
    cx: float,
    cy: float,
    s: float,
    nodes: list[Node],
    solid: list[tuple[int, int]],
    dashed: list[tuple[int, int]],
) -> list[str]:
    parts: list[str] = []
    for n in nodes:
        parts.append(draw_cylinder(cx, cy, n, s) if n.kind == "db" else draw_module(cx, cy, n, s))
    for a, b in solid:
        parts.append(draw_pipe(node_anchor(cx, cy, nodes[a], s), node_anchor(cx, cy, nodes[b], s), dashed=False))
    for a, b in dashed:
        parts.append(draw_pipe(node_anchor(cx, cy, nodes[a], s), node_anchor(cx, cy, nodes[b], s), dashed=True))
    return parts


def render_overview(lang: str) -> str:
    zh = lang == "zh"

    def L(title_zh: str, sub_zh: str, title_en: str, sub_en: str) -> tuple[str, str]:
        return (title_zh, sub_zh) if zh else (title_en, sub_en)

    def box(title: tuple[str, str], ix: float, iy: float, pal: str, kind: str = "module", w: float = 1.35) -> Node:
        return Node(
            ix=ix,
            iy=iy,
            label=title[0],
            sub=title[1],
            palette=pal,
            kind=kind,
            w=w,
            h=0.62 if kind != "db" else 0.72,
        )

    heading = "InsightHub v1.1.0 架构总览" if zh else "InsightHub v1.1.0 architecture overview"
    sub = (
        "五个 Compose 服务 · 三个命名卷 · 按需外部模型 · 搜索与问答分叉 · AnalysisRun 可选"
        if zh
        else "Five Compose services · three volumes · on-demand providers · search/Ask split · optional AnalysisRun"
    )
    cap1 = "① 访问与部署（Compose 服务，不是 FastAPI 内部模块）" if zh else "1. Access and Compose runtime (services, not FastAPI modules)"
    cap2 = "② URL 获取（站点路由 + SSRF）" if zh else "2. URL acquisition (site routing + SSRF)"
    cap3 = "③ 知识处理（提取与索引为默认；分析 / 问答 / 关联收集为按需）" if zh else "3. Knowledge processing (extract/index default; analysis/Ask/linked on-demand)"

    layer1 = [
        box(L("浏览器", "主机 WEB_PORT 8080", "Browser", "host WEB_PORT 8080"), 0.0, 0.2, "cyan", w=1.5),
        box(L("Nginx 前端", "容器 :80 · React", "Nginx frontend", "container :80 · React"), 3.4, 0.2, "cyan", w=1.55),
        box(L("FastAPI", "容器 :8090 · REST", "FastAPI", "container :8090 · REST"), 6.8, 0.2, "teal", w=1.55),
        box(L("RQ Worker", "同镜像 · 消费队列", "RQ Worker", "same image · consume jobs"), 6.8, 2.1, "teal", w=1.6),
        box(L("PostgreSQL 17", "Compose 服务 · pgvector", "PostgreSQL 17", "Compose service · pgvector"), 10.4, 0.2, "cyan", "db", 1.55),
        box(L("Redis", "Compose 服务 · RQ", "Redis", "Compose service · RQ"), 10.4, 2.1, "cyan", "db", 1.45),
        box(L("app_data 卷", "原文与 Vault", "app_data volume", "files and vault"), 13.8, 1.1, "teal", "db", 1.5),
        box(L("外部 Provider", "按需 Chat / 向量 / 配图", "External providers", "on-demand chat / embed / image"), 3.4, -1.9, "lavender", w=1.85),
    ]
    layer2 = [
        box(L("提交 URL", "url_acquirer", "Submitted URL", "url_acquirer"), 0.0, 0.3, "cyan", w=1.5),
        box(L("FxEmbed v2", "公开 X / Twitter 状态", "FxEmbed v2", "public X / Twitter status"), 3.6, -1.5, "lavender", w=1.7),
        box(L("Crawl4AI 0.9.5", "其他公开网页 / GitHub", "Crawl4AI 0.9.5", "other public web / GitHub"), 3.6, 1.9, "teal", w=1.75),
        box(L("SSRF 防护", "请求前 + 出站过滤", "SSRF guards", "pre-request + egress"), 7.4, 1.9, "yellow", w=1.6),
        box(L("AcquisitionPayload", "Markdown 正文", "AcquisitionPayload", "markdown body"), 11.2, 0.3, "coral", w=1.75),
    ]
    layer3 = [
        box(L("Source + 原文", "不可变字节", "Source + raw", "immutable bytes"), 0.0, 0.2, "cyan", w=1.55),
        box(L("ExtractionService", "文档提取器", "ExtractionService", "document extractors"), 3.6, 0.2, "teal", w=1.65),
        box(L("ContentChunk", "检索语料", "ContentChunk", "search corpus"), 7.2, 0.2, "teal", w=1.5),
        box(L("搜索", "FTS / trigram / 可选向量", "Search", "FTS / trigram / optional vectors"), 10.8, -1.6, "teal", w=1.8),
        box(L("问答 Ask", "Chat + 引用校验", "Ask", "Chat + citation checks"), 10.8, 2.0, "coral", w=1.6),
        box(L("AnalysisRun", "按需 · 非检索前置", "AnalysisRun", "on-demand · not a search gate"), 7.2, 2.0, "lavender", w=1.7),
        box(L("有界关联收集", "限额 · 关系边 · 可选分析", "Bounded linked collection", "limits · edges · optional analysis"), 3.6, 2.0, "yellow", w=1.85),
    ]

    s = 30.0
    parts = [
        f'<text x="56" y="52" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="28" font-weight="700" fill="#123">{heading}</text>',
        f'<text x="56" y="82" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="15" fill="#456">{sub}</text>',
        f'<text x="56" y="130" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="16" font-weight="600" fill="#1A7A6A">{cap1}</text>',
        f'<text x="56" y="620" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="16" font-weight="600" fill="#3B6BB5">{cap2}</text>',
        f'<text x="56" y="1080" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="16" font-weight="600" fill="#8A4E12">{cap3}</text>',
    ]
    parts.extend(_overview_cluster(90.0, 360.0, s, layer1, [(0, 1), (1, 2), (2, 3), (2, 4), (2, 5), (3, 4), (3, 5), (2, 6), (3, 6)], [(2, 7), (3, 7)]))
    parts.extend(_overview_cluster(90.0, 820.0, s, layer2, [(0, 1), (0, 2), (2, 3), (1, 4), (3, 4)], []))
    parts.extend(
        _overview_cluster(
            90.0,
            1280.0,
            s,
            layer3,
            [(0, 1), (1, 2), (2, 3)],
            [(2, 4), (2, 5), (0, 6)],
        )
    )
    note = (
        "实线为默认路径。虚线为按需能力。FastAPI 不内嵌 PostgreSQL / Redis / Worker。"
        "API 经 Redis/RQ 投递任务，Worker 消费。搜索不经过 Chat。提取与索引不要求先完成 AnalysisRun。"
        "关联收集有策略限额；关系边、提取成功与分析成功是不同阶段。"
        if zh
        else "Solid: default path. Dashed: on-demand. PostgreSQL, Redis, and the Worker are Compose services, not FastAPI modules. "
        "API enqueues on Redis/RQ; the Worker consumes. Search does not go through Chat. Extraction and indexing do not require AnalysisRun. "
        "Linked collection is bounded; relation edges, extraction, and analysis are separate stages."
    )
    parts.append(
        f'<text x="56" y="1620" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="14" fill="#345">{note}</text>'
    )
    return wrap_svg(1400, 1680, "\n".join(parts), heading)


RENDERERS = {
    "architecture": render_architecture,
    "architecture-overview": render_overview,
    "ingest-to-evidence": render_ingest,
    "docker-topology": render_docker,
    "models-and-retrieval": render_retrieval,
    "url-acquisition": render_url_acquisition,
    "linked-collection": render_linked,
    "user-workflow": render_user_workflow,
}


def main() -> int:
    for name, fn in RENDERERS.items():
        for lang in ("en", "zh"):
            out_dir = OUT / lang
            out_dir.mkdir(parents=True, exist_ok=True)
            svg = fn(lang)
            path = out_dir / f"{name}.svg"
            path.write_text(svg, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())