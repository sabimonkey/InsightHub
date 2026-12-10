from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import asyncio
import socket
from threading import Thread
from urllib.parse import quote

import httpx
import pytest

from app.services.extraction.egress_proxy import CrawlEgressProxy
from app.services.extraction.ssrf import SsrfError


def _resolver(host: str) -> list[str]:
    if host == "mixed.example":
        return ["93.184.216.34", "127.0.0.1"]
    return ["93.184.216.34"]


def test_loopback_proxy_denies_private_http_destination_without_contacting_target():
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            return

    target = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=target.serve_forever, daemon=True)
    thread.start()
    proxy = CrawlEgressProxy(max_bytes=4096, resolver=_resolver)
    try:
        target_url = f"http://127.0.0.1:{target.server_port}/secret"
        with httpx.Client(proxy=proxy.server, trust_env=False, timeout=2) as client:
            response = client.get(target_url)
        assert response.status_code == 403
        assert hits == []
    finally:
        proxy.close()
        target.shutdown()
        target.server_close()
        thread.join(timeout=2)


def test_loopback_proxy_blocks_redirect_to_private_destination(monkeypatch):
    private_hits = []

    class PrivateHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            private_hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            return

    private_target = ThreadingHTTPServer(("127.0.0.1", 0), PrivateHandler)
    private_thread = Thread(target=private_target.serve_forever, daemon=True)
    private_thread.start()

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{private_target.server_port}/private")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args):
            return

    redirect_origin = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    redirect_thread = Thread(target=redirect_origin.serve_forever, daemon=True)
    redirect_thread.start()
    proxy = CrawlEgressProxy(max_bytes=4096, resolver=_resolver)
    open_pinned = proxy._open_pinned

    def connect_test_origin(addresses, port):
        if addresses == ["93.184.216.34"] and port == 80:
            return socket.create_connection(("127.0.0.1", redirect_origin.server_port), timeout=2)
        return open_pinned(addresses, port)

    monkeypatch.setattr(proxy, "_open_pinned", connect_test_origin)
    try:
        with httpx.Client(proxy=proxy.server, trust_env=False, timeout=2, follow_redirects=True) as client:
            response = client.get("http://redirect.example/start")
        assert response.status_code == 403
        assert private_hits == []
    finally:
        proxy.close()
        redirect_origin.shutdown()
        redirect_origin.server_close()
        redirect_thread.join(timeout=2)
        private_target.shutdown()
        private_target.server_close()
        private_thread.join(timeout=2)


def test_dns_rebinding_mixed_public_and_private_answers_are_rejected():
    proxy = CrawlEgressProxy(max_bytes=4096, resolver=_resolver)
    try:
        with pytest.raises(SsrfError):
            proxy._connect_pinned("mixed.example", 443)
    finally:
        proxy.close()


def test_proxy_shares_byte_budget_across_requests():
    proxy = CrawlEgressProxy(max_bytes=32, resolver=_resolver)
    try:
        assert proxy._consume(20) is True
        assert proxy._consume(13) is False
        assert proxy._consume(12) is True
    finally:
        proxy.close()


def test_crawl4ai_chromium_hook_blocks_private_subresource_before_contact():
    from playwright.async_api import async_playwright

    from app.services.extraction.crawl4ai_acquirer import filter_crawl_request

    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"private target reached")

        def log_message(self, *_args):
            return

    target = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=target.serve_forever, daemon=True)
    thread.start()
    target_url = f"http://127.0.0.1:{target.server_port}/private"

    async def probe():
        blocked = []
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context()
            await context.route("**/*", lambda route: filter_crawl_request(route, blocked))
            page = await context.new_page()
            await page.goto("data:text/html," + quote("<html><body>probe</body></html>"))
            await page.evaluate("url => fetch(url).catch(() => null)", target_url)
            await browser.close()
        return blocked

    try:
        blocked = asyncio.run(probe())
        assert target_url in blocked
        assert hits == []
    finally:
        target.shutdown()
        target.server_close()
        thread.join(timeout=2)
