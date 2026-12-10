import httpx

from app.services.extraction.url_acquirer import acquire_url
from app.services.linked_collection.service import decide_link
from app.services.extraction.x_tweet import extract_x_tweet, is_x_status_url, tweet_id_from_url

TARGET = "https://x.com/argona0x/status/2110045296902164532?s=46"
CANONICAL = "https://x.com/argona0x/status/2110045296902164532"
FX_URL = "https://api.fxtwitter.com/2/status/2110045296902164532"


def _fx_payload(*, code=200, text="A public post recommends this project: https://t.co/repo"):
    return {
        "code": code,
        "status": {
            "type": "status",
            "id": "2110045296902164532",
            "url": CANONICAL,
            "text": text,
            "created_at": "2026-10-28T12:00:00Z",
            "raw_text": {
                "text": text,
                "display_text_range": [0, len(text)],
                "facets": [{
                    "type": "url",
                    "indices": [45, len(text)],
                    "original": "https://t.co/repo",
                    "replacement": "https://github.com/example/project",
                    "display": "github.com/example/project",
                }],
            },
            "author": {"name": "Argona", "screen_name": "argona0x"},
        },
    }


def _mock_client(response: httpx.Response, calls: list[str] | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        return response

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_tweet_id_and_url_detection():
    assert is_x_status_url(TARGET)
    assert tweet_id_from_url(TARGET) == "2110045296902164532"
    assert tweet_id_from_url(CANONICAL) == "2110045296902164532"


def test_fxembed_v2_success_includes_post_metadata_and_expanded_links():
    calls: list[str] = []
    client = _mock_client(httpx.Response(200, json=_fx_payload()), calls)
    payload = extract_x_tweet(TARGET, timeout=2, client=client, resolver=lambda _h: ["93.184.216.34"])
    assert payload is not None
    assert payload.status == "SUCCEEDED"
    assert "public post recommends" in payload.blocks[0].content
    assert payload.metadata["acquisition_mode"] == "FXEMBED_V2"
    assert payload.metadata["author"] == "Argona"
    assert payload.metadata["published_at"] == "2026-10-28T12:00:00Z"
    link = payload.metadata["source_links"][0]
    assert link["original_url"] == "https://t.co/repo"
    assert link["resolved_url"] == "https://github.com/example/project"
    assert calls == [FX_URL]


def test_realistic_author_project_context_selects_expanded_github_link():
    text = (
        "Codex released hooks today, so I ported Ralph Loop from Claude Code over to Codex, and made some improvements along the way.\n\n"
        "No more early stops, Codex can't stop until the plan is 100% done and passes quality gates in a tamper-proof way.\n\n"
        "https://t.co/ggvr7FPx4U"
    )
    body = _fx_payload(text=text)
    body["status"]["raw_text"]["facets"][0].update({
        "original": "https://t.co/ggvr7FPx4U",
        "replacement": "https://github.com/treygoff24/autonomous-loop",
        "display": "github.com/treygoff24/aut…",
    })
    payload = extract_x_tweet(
        TARGET,
        timeout=2,
        client=_mock_client(httpx.Response(200, json=body)),
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert payload is not None and payload.status == "SUCCEEDED"
    link = payload.metadata["source_links"][0]
    assert "ported Ralph Loop" in link["context_excerpt"]
    decision = decide_link(link["resolved_url"], link["anchor_text"], link["context_excerpt"], CANONICAL)
    assert decision["selected"] is True
    assert decision["role"] == "RECOMMENDS"


def test_fxembed_v2_x_article_body_and_markdown_links_are_preserved():
    body = _fx_payload()
    body["status"]["article"] = {
        "title": "Project notes",
        "content": {
            "blocks": [
                {"type": "header-one", "text": "Project overview", "entityRanges": []},
                {"type": "unstyled", "text": "Source code: repo", "entityRanges": [{"key": 0, "offset": 14, "length": 4}]},
            ],
            "entityMap": [{"key": "0", "value": {"type": "MARKDOWN", "data": {"markdown": "[repo](https://github.com/example/project)"}}}],
        },
    }
    payload = extract_x_tweet(
        TARGET,
        timeout=2,
        client=_mock_client(httpx.Response(200, json=body)),
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert payload is not None and payload.title == "Project notes"
    assert payload.metadata["content_completeness"] == "x_article"
    assert any("Project overview" in block.content for block in payload.blocks)
    assert payload.metadata["source_links"][-1]["resolved_url"] == "https://github.com/example/project"


def test_fxembed_access_restricted_and_missing_post_are_terminal():
    for response, code in (
        (httpx.Response(403, text="forbidden"), "X_ACCESS_RESTRICTED"),
        (httpx.Response(404, text="missing"), "X_TWEET_NOT_FOUND"),
        (httpx.Response(200, json={"code": 404, "status": None}), "X_TWEET_NOT_FOUND"),
        (httpx.Response(429, text="rate limited"), "X_RATE_LIMITED"),
    ):
        payload = extract_x_tweet(
            TARGET,
            timeout=2,
            client=_mock_client(response),
            resolver=lambda _h: ["93.184.216.34"],
        )
        assert payload is not None and payload.status == "FAILED"
        assert payload.error_code == code


def test_fxembed_does_not_fall_back_to_other_x_interfaces():
    payload = extract_x_tweet(
        TARGET,
        timeout=2,
        client=_mock_client(httpx.Response(200, json={"code": 200, "status": None})),
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert payload is not None and payload.error_code == "X_RESPONSE_INVALID"


def test_url_router_returns_fxembed_result_for_x_without_visiting_x_page():
    calls: list[str] = []
    client = _mock_client(httpx.Response(200, json=_fx_payload()), calls)
    payload = acquire_url(
        TARGET,
        timeout=2,
        max_bytes=100_000,
        client=client,
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert payload.status == "SUCCEEDED"
    assert calls == [FX_URL]
