"""Per-crawl HTTP proxy that validates and pins every outbound destination."""

from __future__ import annotations

import select
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from app.services.extraction.ssrf import SsrfError, resolve_public_host_addresses


class CrawlEgressProxy:
    """Loopback-only proxy for Chromium; no direct-network fallback is provided."""

    def __init__(self, *, max_bytes: int, timeout_seconds: float = 20, resolver=None) -> None:
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds
        self.resolver = resolver
        self._last_request: dict[str, float] = {}
        self._rate_lock = threading.Lock()
        self._budget_lock = threading.Lock()
        self._bytes_used = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, _format, *_args):
                return

            def do_CONNECT(self):  # noqa: N802
                try:
                    host, port = _parse_authority(self.path)
                    if port != 443:
                        return self._deny("Only HTTPS CONNECT on port 443 is allowed.")
                    upstream = owner._connect_pinned(host, port)
                except (SsrfError, ValueError, OSError):
                    return self._deny("Outbound destination rejected.")
                try:
                    self.send_response(200, "Connection Established")
                    self.end_headers()
                    self.connection.settimeout(owner.timeout_seconds)
                    upstream.settimeout(owner.timeout_seconds)
                    self._tunnel(upstream)
                finally:
                    upstream.close()

            def do_GET(self):  # noqa: N802
                self._forward_http("GET")

            def do_HEAD(self):  # noqa: N802
                self._forward_http("HEAD")

            def do_OPTIONS(self):  # noqa: N802
                self._forward_http("OPTIONS")

            def do_POST(self):  # noqa: N802
                self._deny("Outbound POST is disabled for crawling.")

            def _forward_http(self, method: str) -> None:
                try:
                    parts = urlsplit(self.path)
                    if parts.scheme.lower() != "http" or not parts.hostname or parts.port not in (None, 80):
                        return self._deny("Only public HTTP on port 80 is allowed.")
                    if parts.username is not None or parts.password is not None:
                        return self._deny("Credentials in URLs are not allowed.")
                    addresses = resolve_public_host_addresses(parts.hostname, owner.resolver)
                    owner._rate_limit(parts.hostname)
                    upstream = owner._open_pinned(addresses, 80)
                except (SsrfError, ValueError, OSError):
                    return self._deny("Outbound destination rejected.")
                try:
                    target = parts.path or "/"
                    if parts.query:
                        target += "?" + parts.query
                    headers = [(key, value) for key, value in self.headers.items()
                               if key.lower() not in {"proxy-authorization", "proxy-connection", "connection", "host"}]
                    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
                    if parts.port is not None:
                        host = f"{host}:{parts.port}"
                    request = [f"{method} {target} HTTP/1.1", f"Host: {host}", "Connection: close"]
                    request.extend(f"{key}: {value}" for key, value in headers)
                    request_bytes = ("\r\n".join(request) + "\r\n\r\n").encode("iso-8859-1")
                    if not owner._consume(len(request_bytes)):
                        return self._deny("Crawl byte budget exceeded.")
                    upstream.sendall(request_bytes)
                    self.connection.settimeout(owner.timeout_seconds)
                    upstream.settimeout(owner.timeout_seconds)
                    self._copy_response(upstream)
                finally:
                    upstream.close()

            def _tunnel(self, upstream: socket.socket) -> None:
                endpoints = (self.connection, upstream)
                try:
                    while True:
                        readable, _, _ = select.select(endpoints, [], [], owner.timeout_seconds)
                        if not readable:
                            return
                        for source in readable:
                            data = source.recv(65536)
                            if not data:
                                return
                            if not owner._consume(len(data)):
                                return
                            destination = upstream if source is self.connection else self.connection
                            destination.sendall(data)
                except (ConnectionResetError, BrokenPipeError, TimeoutError):
                    return

            def _copy_response(self, upstream: socket.socket) -> None:
                while True:
                    data = upstream.recv(65536)
                    if not data:
                        return
                    if not owner._consume(len(data)):
                        return
                    self.connection.sendall(data)

            def _deny(self, message: str) -> None:
                body = message.encode("utf-8")
                try:
                    self.send_response(403)
                    self.send_header("Connection", "close")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, name="insighthub-crawl-egress", daemon=True)
        self._thread.start()

    @property
    def server(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def _connect_pinned(self, host: str, port: int) -> socket.socket:
        addresses = resolve_public_host_addresses(host, self.resolver)
        self._rate_limit(host)
        return self._open_pinned(addresses, port)

    def _open_pinned(self, addresses: list[str], port: int) -> socket.socket:
        last_error = None
        for address in addresses:
            try:
                # Connecting to the validated IP avoids a second DNS lookup.
                return socket.create_connection((address, port), timeout=self.timeout_seconds)
            except OSError as exc:
                last_error = exc
        if last_error:
            raise last_error
        raise OSError("No public address available")

    def _rate_limit(self, host: str) -> None:
        key = host.lower().rstrip(".")
        with self._rate_lock:
            now = time.monotonic()
            delay = max(0.0, 0.2 - (now - self._last_request.get(key, 0.0)))
            self._last_request[key] = now + delay
        if delay:
            time.sleep(delay)

    def _consume(self, amount: int) -> bool:
        with self._budget_lock:
            if self._bytes_used + amount > self.max_bytes:
                return False
            self._bytes_used += amount
            return True


def _parse_authority(value: str) -> tuple[str, int]:
    parts = urlsplit(f"https://{value}")
    if not parts.hostname or parts.port is None or parts.username is not None or parts.password is not None:
        raise ValueError("Invalid CONNECT authority")
    return parts.hostname, parts.port
