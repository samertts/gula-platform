from __future__ import annotations

import ipaddress
import json
import logging
import os
import socket
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app._compat import UTC
from app.control_plane.registry.component import ComponentRegistry
from app.core.self_healing import health as self_heal_health

logger = logging.getLogger("gula.control_plane.registry.health")

_ALLOWED_HOSTS_ENV = "GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS"
_ALLOW_LOOPBACK_ENV = "GULA_CONTROL_PLANE_HEALTH_ALLOW_LOOPBACK"
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_NON_LOOPBACK_PORTS = frozenset({80, 443})
_MAX_RESPONSE_BYTES = 64 * 1024
_STREAM_CHUNK_BYTES = 4 * 1024
_CONNECT_TIMEOUT_SECONDS = 2.0
_READ_TIMEOUT_SECONDS = 2.0
_WRITE_TIMEOUT_SECONDS = 2.0
_POOL_TIMEOUT_SECONDS = 2.0

_IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


def _env_flag(name: str) -> bool:
    """Parse a conservative boolean opt-in; anything else is false (fail closed)."""
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _allowed_health_hosts() -> frozenset[str]:
    configured = os.getenv(_ALLOWED_HOSTS_ENV, "")
    return frozenset(host.strip().lower() for host in configured.split(",") if host.strip())


def _numeric_ipv4(host: str) -> ipaddress.IPv4Address | None:
    """Canonicalize inet_aton-compatible IPv4 spellings (decimal, hex, octal, shorthand).

    glibc's resolver accepts forms such as ``2130706433``, ``0x7f000001``,
    ``017700000001`` and ``127.1`` as 127.0.0.1.  Resolver-based validation alone
    would therefore let an allow-listed "hostname" reach loopback/private space.
    Only numeric-looking strings are passed to inet_aton, so ordinary hostnames
    cannot be silently reinterpreted as addresses here.
    """
    if not host or not set(host.lower()) <= set("0123456789abcdefx."):
        return None
    try:
        return ipaddress.IPv4Address(socket.inet_aton(host))
    except (OSError, ValueError):
        return None


def _parse_ip_literal(host: str) -> _IPAddress | None:
    """Return an address for standard or numeric IP spellings, else None."""
    candidate = host.strip("[]")
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        return _numeric_ipv4(candidate)


def _effective_addresses(address: _IPAddress) -> tuple[_IPAddress, ...]:
    """Expose IPv4 embedded in IPv6 forms so mapped/6to4 tricks cannot hide it.

    ``ipaddress`` does not classify ::ffff:127.0.0.1 as a loopback or private
    IPv6 address in every supported runtime, so the embedded IPv4 address is
    checked explicitly alongside the original address.
    """
    if isinstance(address, ipaddress.IPv6Address):
        embedded = address.ipv4_mapped or address.sixtofour
        if embedded is None:
            packed = address.packed
            # IPv4-compatible ::a.b.c.d, excluding :: and ::1 which keep their
            # special unspecified/loopback classification on the original address.
            if packed[:12] == bytes(12) and packed[12:] not in (bytes(4), b"\x00\x00\x00\x01"):
                embedded = ipaddress.IPv4Address(packed[12:])
        if embedded is not None:
            return (address, embedded)
    return (address,)


def _is_loopback_address(address: _IPAddress) -> bool:
    return any(candidate.is_loopback for candidate in _effective_addresses(address))


def _is_public_address(address: _IPAddress) -> bool:
    """Fail closed for every non-global address class, including CGNAT and doc ranges."""
    for candidate in _effective_addresses(address):
        if (
            candidate.is_private
            or candidate.is_loopback
            or candidate.is_link_local
            or candidate.is_multicast
            or candidate.is_reserved
            or candidate.is_unspecified
            or not candidate.is_global
        ):
            return False
    return True


def _resolve_addresses(host: str, port: int) -> tuple[_IPAddress, ...]:
    """Resolve with the stdlib only, converting resolution failures into rejections."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"Could not resolve health endpoint host: {exc}") from exc

    addresses: list[_IPAddress] = []
    for info in infos:
        sockaddr = info[4]
        raw_host = sockaddr[0] if isinstance(sockaddr, tuple) else sockaddr
        try:
            addresses.append(ipaddress.ip_address(str(raw_host).split("%", 1)[0]))
        except ValueError as exc:
            raise ValueError("Health endpoint resolver returned an invalid address") from exc
    if not addresses:
        raise ValueError("Health endpoint resolver returned no addresses")
    return tuple(addresses)


def _validate_destination(host: str, port: int) -> tuple[_IPAddress, ...]:
    """Validate every address a configured host may resolve to.

    Policy: the pre-existing literal loopback hosts (localhost, 127.0.0.1, ::1)
    remain usable for local component checks and must resolve to loopback.  All
    other loopback targets require the explicit ``GULA_CONTROL_PLANE_HEALTH_ALLOW_LOOPBACK``
    opt-in.  Everything else must be globally routable; a multi-answer DNS
    response is rejected if *any* answer is non-public.
    """
    literal = _parse_ip_literal(host)
    addresses = (literal,) if literal is not None else _resolve_addresses(host, port)
    literal_loopback = host in _LOOPBACK_HOSTS

    if literal_loopback and not all(_is_loopback_address(addr) for addr in addresses):
        raise ValueError("Literal loopback health endpoint resolved to a non-loopback address")

    for address in addresses:
        if _is_loopback_address(address):
            if not literal_loopback and not _env_flag(_ALLOW_LOOPBACK_ENV):
                raise ValueError(
                    "Health endpoint resolves to loopback; explicitly enable "
                    f"{_ALLOW_LOOPBACK_ENV} to allow loopback targets"
                )
            continue
        if not _is_public_address(address):
            raise ValueError("Health endpoint resolves to a non-public address")
    return addresses


@dataclass(frozen=True)
class _ValidatedTarget:
    url: str
    host: str
    netloc: str
    port: int
    scheme: str
    addresses: tuple[_IPAddress, ...]


def _validate_health_endpoint(url: str) -> _ValidatedTarget:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError("Health endpoints must use http(s) and include a hostname")
    if parsed.username or parsed.password or parsed.fragment or "@" in parsed.netloc:
        raise ValueError("Health endpoints may not contain credentials, userinfo, or fragments")
    try:
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValueError("Health endpoint port is invalid") from exc
    port = (443 if parsed.scheme == "https" else 80) if parsed_port is None else parsed_port

    literal_loopback = host in _LOOPBACK_HOSTS
    if not literal_loopback and host not in _allowed_health_hosts():
        raise ValueError(f"Health endpoint host is not in {_ALLOWED_HOSTS_ENV}")
    if parsed.scheme != "https" and not literal_loopback:
        raise ValueError("Non-loopback health endpoints must use HTTPS")
    if not literal_loopback and port not in _NON_LOOPBACK_PORTS:
        raise ValueError("Non-loopback health endpoints may only use ports 80 and 443")

    return _ValidatedTarget(
        url=url,
        host=host,
        netloc=parsed.netloc,
        port=port,
        scheme=parsed.scheme,
        addresses=_validate_destination(host, port),
    )


def validate_health_endpoint(url: str) -> str:
    """Reject non-allowlisted or non-public health targets before any request is made.

    Kept as a string-in/string-out compatibility wrapper around the richer
    internal validation result used by ``HealthAggregator``.
    """
    return _validate_health_endpoint(url).url


def _ascii_host(host: str) -> str:
    """Return the IDNA-ASCII form of a validated host, leaving IP literals intact."""
    if _parse_ip_literal(host) is not None:
        return host
    return host.encode("idna").decode("ascii")


def _ascii_host_header(target: _ValidatedTarget) -> str:
    """Build an ASCII ``Host`` value, preserving explicit ports and IPv6 brackets.

    Real HTTP client transports encode header values as ASCII; a raw Unicode
    IDN in ``Host`` raises ``UnicodeEncodeError`` in httpx 0.28.1.  The punycode
    form is the on-wire equivalent of the configured IDN and keeps virtual
    hosting intact.  IPv6 literals already contain colons and brackets, so the
    original bracketed netloc is preserved rather than IDNA-encoded.
    """
    netloc = urlsplit(target.url).netloc
    if netloc.startswith("["):
        end = netloc.find("]")
        if end != -1:
            return netloc
    _host_part, separator, port_part = netloc.rpartition(":")
    if separator and port_part.isdigit():
        return f"{_ascii_host(target.host)}:{port_part}"
    return _ascii_host(target.host)


def _pinned_request_url(target: _ValidatedTarget) -> tuple[str, dict[str, str], dict[str, str]]:
    """Build a request that connects only to the address validated earlier.

    DNS rebinding is prevented by connecting to the validated IP literal
    instead of the hostname, so httpx/httpcore cannot perform a second name
    lookup at connect time.  The configured hostname is preserved in the HTTP
    ``Host`` header (virtual hosting, IDNA-ASCII encoded) and, for HTTPS, in
    the httpcore ``sni_hostname`` extension so certificate verification still
    uses the configured name rather than the IP.  If a future transport ignores
    that extension, certificate verification fails against the IP and the check
    fails closed instead of silently connecting elsewhere.  Only the first
    validated address is used: mixed or unsafe DNS answers were already
    rejected, and there is deliberately no fallback to an unvalidated address.

    Residual risk: the guard trusts the resolver answer it validated, so a
    compromised local resolver/hosts file at validation time is out of scope;
    TLS hostname verification relies on httpx/httpcore honoring the extension
    (failure to honor it causes a certificate error, not a broader connection).
    """
    literal = _parse_ip_literal(target.host)
    if literal is not None and literal.compressed == target.host:
        return target.url, {"Accept-Encoding": "identity"}, {}

    pinned = target.addresses[0]
    host_text = pinned.compressed
    if isinstance(pinned, ipaddress.IPv6Address):
        host_text = f"[{host_text}]"
    pinned_netloc = f"{host_text}:{target.port}"
    parsed = urlsplit(target.url)
    pinned_url = urlunsplit((parsed.scheme, pinned_netloc, parsed.path, parsed.query, ""))

    headers = {"Host": _ascii_host_header(target), "Accept-Encoding": "identity"}
    extensions: dict[str, str] = {}
    if target.scheme == "https":
        extensions["sni_hostname"] = _ascii_host(target.host)
    return pinned_url, headers, extensions


async def _read_bounded_body(response: Any) -> bytes:
    """Stream raw body chunks and fail closed once the byte cap is exceeded.

    ``aiter_bytes`` decodes compression before returning a chunk, so a small
    compressed response could allocate far more than the cap in one step. Raw
    chunking plus ``Accept-Encoding: identity`` keeps both network and buffered
    bytes bounded; a server that ignores the header fails JSON decoding.
    """
    body = bytearray()
    async for chunk in response.aiter_raw(chunk_size=_STREAM_CHUNK_BYTES):
        body.extend(chunk)
        if len(body) > _MAX_RESPONSE_BYTES:
            raise ValueError(f"Health endpoint response exceeds {_MAX_RESPONSE_BYTES} bytes")
    return bytes(body)


def _decode_body(body: bytes) -> Any:
    """Match httpx ``Response.json()`` semantics without buffering via httpx."""
    if not body:
        return {}
    return json.loads(body)


@dataclass
class ComponentHealth:
    name: str
    status: str = "unknown"
    latency_ms: float = 0.0
    error: str | None = None
    last_checked: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    details: dict[str, Any] = field(default_factory=dict)


class HealthAggregator:
    def __init__(self, registry: ComponentRegistry):
        self._registry = registry
        self._health_cache: dict[str, ComponentHealth] = {}

    async def check_component(self, name: str) -> ComponentHealth:
        comp = self._registry.get(name)
        if not comp:
            return ComponentHealth(name=name, status="not_found", error="Component not registered")

        health = ComponentHealth(name=name)
        try:
            if comp.health_endpoint:
                import httpx

                target = _validate_health_endpoint(comp.health_endpoint)
                pinned_url, headers, extensions = _pinned_request_url(target)
                timeout = httpx.Timeout(
                    connect=_CONNECT_TIMEOUT_SECONDS,
                    read=_READ_TIMEOUT_SECONDS,
                    write=_WRITE_TIMEOUT_SECONDS,
                    pool=_POOL_TIMEOUT_SECONDS,
                )
                limits = httpx.Limits(max_connections=1, max_keepalive_connections=0)
                # trust_env=False blocks HTTP(S)_PROXY from redirecting the pinned
                # connection; redirects stay disabled at both client and request level.
                async with (
                    httpx.AsyncClient(
                        timeout=timeout,
                        limits=limits,
                        trust_env=False,
                        follow_redirects=False,
                    ) as client,
                    client.stream(
                        "GET",
                        pinned_url,
                        headers=headers,
                        extensions=extensions,
                        follow_redirects=False,
                    ) as response,
                ):
                    body = await _read_bounded_body(response)
                    health.status = "healthy" if response.is_success else "unhealthy"
                    health.details = _decode_body(body)
            else:
                health.status = "registered"
        except Exception as e:
            health.status = "unreachable"
            health.error = str(e)

        health.last_checked = datetime.now(UTC).isoformat()
        self._health_cache[name] = health
        return health

    async def aggregate(self) -> dict[str, Any]:
        components = self._registry.list()
        results: list[ComponentHealth] = []
        for comp in components:
            cached = self._health_cache.get(comp.name)
            if cached:
                results.append(cached)
            else:
                results.append(ComponentHealth(name=comp.name, status=comp.status.value))

        circuit_health = self_heal_health.to_dict() if hasattr(self_heal_health, "to_dict") else {}

        total = len(results)
        healthy = sum(1 for r in results if r.status in ("healthy", "active", "registered"))
        degraded = sum(1 for r in results if r.status in ("degraded", "unhealthy", "unreachable"))

        return {
            "grade": "GREEN" if healthy == total else ("YELLOW" if degraded < total else "RED"),
            "total_components": total,
            "healthy": healthy,
            "degraded": degraded,
            "components": {
                r.name: {"status": r.status, "error": r.error, "last_checked": r.last_checked}
                for r in results
            },
            "circuit_breakers": circuit_health,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    async def get_health(self, name: str) -> ComponentHealth | None:
        return self._health_cache.get(name)

    def clear_cache(self) -> None:
        self._health_cache.clear()
