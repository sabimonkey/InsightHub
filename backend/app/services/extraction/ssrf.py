import ipaddress
import socket
from urllib.parse import urlsplit

from app.services.ingestion.errors import IngestionError


class SsrfError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.code = "SSRF_BLOCKED"
        self.message = message


def assert_public_http_url(url: str, resolver=None) -> str:
    try:
        parts = urlsplit(url.strip())
        # Accessing port also validates malformed/out-of-range port syntax.
        _ = parts.port
    except ValueError as exc:
        raise SsrfError("URL 格式无效。") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise SsrfError("只允许访问 http 或 https URL。")
    if parts.username is not None or parts.password is not None:
        raise SsrfError("URL 不允许包含用户名或密码。")
    host = parts.hostname
    if not host:
        raise SsrfError("URL 缺少主机名。")
    resolve_public_host_addresses(host, resolver)
    return url


def resolve_public_host_addresses(host: str, resolver=None) -> list[str]:
    """Resolve once, validate every answer, and return IPs for pinned connects."""
    lowered = host.lower().rstrip(".")
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(".localhost"):
        raise SsrfError("拒绝访问本地地址。")
    try:
        literal = ipaddress.ip_address(lowered)
    except ValueError:
        literal = None
    if literal is not None:
        _reject_ip(literal)
        return [str(literal)]
    lookup = resolver or _default_resolve
    try:
        addresses = lookup(lowered)
    except socket.gaierror as exc:
        raise SsrfError("无法解析主机名。") from exc
    if not addresses:
        raise SsrfError("主机名没有可用地址。")
    resolved = []
    for address in addresses:
        parsed = ipaddress.ip_address(address)
        _reject_ip(parsed)
        resolved.append(str(parsed))
    return resolved


def _default_resolve(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return [item[4][0] for item in infos]


def _reject_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    ):
        raise SsrfError("拒绝访问非公网地址。")


def ensure_not_ingestion_error(exc: Exception) -> None:
    if isinstance(exc, IngestionError):
        raise exc
