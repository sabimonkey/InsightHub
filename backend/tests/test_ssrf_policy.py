import pytest

from app.services.extraction.ssrf import SsrfError, assert_public_http_url


@pytest.mark.parametrize(
    "url",
    [
        "http://user:password@example.com/path",
        "https://user@example.com/path",
        "file:///etc/passwd",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://169.254.169.254/latest/meta-data/",
        "https://example.com:99999/path",
    ],
)
def test_rejects_unsafe_or_invalid_urls(url):
    with pytest.raises(SsrfError):
        assert_public_http_url(url, resolver=lambda _host: ["93.184.216.34"])


def test_rejects_hostname_resolving_to_any_non_public_ip():
    with pytest.raises(SsrfError):
        assert_public_http_url(
            "https://example.com/",
            resolver=lambda _host: ["93.184.216.34", "10.0.0.5"],
        )


def test_accepts_public_url_when_all_addresses_are_global():
    assert assert_public_http_url(
        "https://example.com/path",
        resolver=lambda _host: ["93.184.216.34"],
    ) == "https://example.com/path"
