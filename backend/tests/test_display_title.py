from types import SimpleNamespace

from app.services.display_title import library_card_title
from app.services.display_title import library_topic_title, library_source_identity
from app.services.analysis.schema import parse_analysis, build_analysis_json_schema


def test_topic_title_uses_analysis_over_author_label_and_filename():
    source = SimpleNamespace(display_name="20261026.png", original_url=None, canonical_url=None, source_type="IMAGE")
    assert library_topic_title(source, document_title="Fred on X", analysis_title="开源 Agent 项目与工作流") == "开源 Agent 项目与工作流"
    assert library_topic_title(source, analysis_summary="多来源采集流程与证据追溯。第二句。") == "多来源采集流程与证据追溯"


def test_legacy_author_label_uses_body_and_separates_identity():
    source = SimpleNamespace(display_name="https://x.com/fred/status/123", original_url="https://x.com/fred/status/123", canonical_url=None, source_type="URL")
    doc = SimpleNamespace(title="Fred on X", metadata_json={})
    assert library_topic_title(source, document_title=doc.title, plain_text="开源网页采集项目介绍\n第二行") == "开源网页采集项目介绍"
    assert library_source_identity(source, doc) == {"source_author": "Fred", "source_platform": "X"}
    assert library_topic_title(source, document_title=doc.title) == "待提取资料主题"


def test_analysis_title_contract_and_legacy_payload_compatibility():
    assert "title" in build_analysis_json_schema()["required"]
    assert parse_analysis('{"title":"资料主题","summary":"摘要"}').title == "资料主题"
    assert parse_analysis('{"summary":"旧摘要"}').title is None


def test_library_card_title_truncates_long_display():
    source = SimpleNamespace(
        source_type="URL",
        display_name="A" * 140,
        original_url="https://x.com/status/1",
        canonical_url=None,
    )
    title = library_card_title(source, document_title=None, analysis_summary=None, max_len=96)
    assert len(title) <= 96
    assert title.endswith("…")


def test_legacy_summary_prefers_existing_topic_phrase():
    source = SimpleNamespace(display_name="Hoodie on X")
    assert library_topic_title(source, analysis_summary="该推文引用前谷歌 CEO 的话，称未来两年是代理时代。", analysis_topics=["AI Agent 发展趋势", "人工智能"]) == "AI Agent 发展趋势"
    assert library_topic_title(source, analysis_summary="作者在 X 上推荐十个频道。", analysis_topics=["AI Agent 学习资源"]) == "AI Agent 学习资源"


def test_long_analysis_title_uses_concise_topic_without_clipping():
    source = SimpleNamespace(display_name="upload.png")
    assert library_topic_title(source, analysis_title="科研类 Claude skill 实测横评：56 个候选 32 个同题对比排名", analysis_topics=["科研类 Claude skill 实测横评"]) == "科研类 Claude skill 实测横评"


def test_short_project_title_is_preserved_over_generic_topics():
    source = SimpleNamespace(display_name="Gk on X")
    assert library_topic_title(source, analysis_title="Horizon：AI 资讯聚合", analysis_topics=["AI", "开源项目"]) == "Horizon：AI 资讯聚合"
