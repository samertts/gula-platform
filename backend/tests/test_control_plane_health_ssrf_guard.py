"""SSRF regression tests for control-plane component health checks.

All DNS answers and HTTP responses are faked; these tests never open a network
connection.  An autouse guard turns any unexpected ``socket.getaddrinfo`` call
into a test failure.
"""

from __future__ import annotations

import gzip
import socket
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest
from app.control_plane.registry.health import (
    _ALLOW_LOOPBACK_ENV,
    _ALLOWED_HOSTS_ENV,
    _MAX_RESPONSE_BYTES,
    _STREAM_CHUNK_BYTES,
    HealthAggregator,
    validate_health_endpoint,
)

_PUBLIC_IP = "93.184.216.34"
_PRIVATE_IP = "10.0.0.5"
_LOOPBACK_IP = "127.0.0.1"
_METADATA_IP = "169.254.169.254"

_DNS_ANSWERS: dict[str, tuple[str, ...]] = {
    "health.internal.example": (_PUBLIC_IP,),
    "other.example": (_PUBLIC_IP,),
    "localhost": (_LOOPBACK_IP,),
    "private.example": (_PRIVATE_IP,),
    "metadata.example": (_METADATA_IP,),
    "loopback.example": (_LOOPBACK_IP,),
    "multi.example": (_PUBLIC_IP, _PRIVATE_IP),
    "malformed.example": ("not-an-ip",),
    "empty.example": (),
    "mapped-private.example": ("::ffff:169.254.169.254",),
    "santé.example": (_PUBLIC_IP,),
}


def _fake_addrinfo(port: int, addresses: tuple[str, ...]) -> list[tuple[Any, ...]]:
    infos: list[tuple[Any, ...]] = []
    for address in addresses:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        infos.append((family, socket.SOCK_STREAM, 6, "", (address, port)))
    return infos


@pytest.fixture(autouse=True)
def _isolated_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(_ALLOWED_HOSTS_ENV, raising=False)
    monkeypatch.delenv(_ALLOW_LOOPBACK_ENV, raising=False)

    def fake_getaddrinfo(
        host: str, port: int | None, *_args: Any, **_kwargs: Any
    ) -> list[tuple[Any, ...]]:
        key = host.lower().rstrip(".")
        if key not in _DNS_ANSWERS:
            raise AssertionError(
                f"Unexpected DNS lookup for {host!r}; tests must never use real DNS"
            )
        return _fake_addrinfo(port or 0, _DNS_ANSWERS[key])

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


class _FakeStreamResponse:
    def __init__(
        self,
        status_code: int = 200,
        chunks: list[bytes] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300
        self._chunks = [b'{"ok": true}'] if chunks is None else chunks
        self._error = error
        self.raw_chunk_sizes: list[int | None] = []

    async def aiter_raw(self, chunk_size: int | None = None) -> AsyncIterator[bytes]:
        self.raw_chunk_sizes.append(chunk_size)
        if self._error is not None:
            raise self._error
        for chunk in self._chunks:
            yield chunk


class _FakeStreamContext:
    def __init__(self, response: _FakeStreamResponse) -> None:
        self.response = response

    async def __aenter__(self) -> _FakeStreamResponse:
        return self.response

    async def __aexit__(self, *_args: object) -> bool:
        return False


class _FakeClient:
    calls: list[tuple[str, str, dict[str, Any]]] = []
    responses: list[_FakeStreamResponse] = []
    instances: list[_FakeClient] = []
    stream_error: Exception | None = None

    def __init__(self, **kwargs: Any) -> None:
        self.client_kwargs = kwargs
        type(self).instances.append(self)

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False

    def stream(self, method: str, url: str, **kwargs: Any) -> _FakeStreamContext:
        self.calls.append((method, url, kwargs))
        if type(self).stream_error is not None:
            raise type(self).stream_error
        if self.responses:
            return _FakeStreamContext(self.responses.pop(0))
        return _FakeStreamContext(_FakeStreamResponse())

    async def get(self, url: str, **_kwargs: Any) -> _FakeStreamResponse:
        raise AssertionError(
            "check_component must stream responses, not buffer them via client.get"
        )


@pytest.fixture
def fake_client(monkeypatch: pytest.MonkeyPatch) -> type[_FakeClient]:
    _FakeClient.calls = []
    _FakeClient.responses = []
    _FakeClient.instances = []
    _FakeClient.stream_error = None
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    return _FakeClient


def _aggregator_with_endpoint(endpoint: str) -> HealthAggregator:
    registry = SimpleNamespace(get=lambda _name: SimpleNamespace(health_endpoint=endpoint))
    return HealthAggregator(registry)  # type: ignore[arg-type]


def test_validate_health_endpoint_accepts_loopback_http() -> None:
    assert (
        validate_health_endpoint("http://127.0.0.1:8080/health/") == "http://127.0.0.1:8080/health/"
    )


def test_validate_health_endpoint_accepts_ipv6_loopback() -> None:
    assert validate_health_endpoint("http://[::1]:8080/health/") == "http://[::1]:8080/health/"


def test_validate_health_endpoint_accepts_configured_https_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, " health.internal.example , other.example ")
    assert (
        validate_health_endpoint("https://health.internal.example/health/")
        == "https://health.internal.example/health/"
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://169.254.169.254/latest/meta-data/",
        "http://service.internal.example/health/",
        "https://user:pass@health.internal.example/health/",
        "https://health.internal.example/health/#fragment",
        "http://127.0.0.2:8080/health/",
        "http://2130706433/health/",
        "http://[::ffff:127.0.0.1]/health/",
        "/relative/health/",
        "file:///etc/passwd",
    ],
)
def test_validate_health_endpoint_rejects_unsafe_targets(endpoint: str) -> None:
    with pytest.raises(ValueError):
        validate_health_endpoint(endpoint)


def test_validate_health_endpoint_rejects_allowlisted_host_over_plain_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    with pytest.raises(ValueError):
        validate_health_endpoint("http://health.internal.example/health/")


def test_validate_health_endpoint_fails_closed_without_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(_ALLOWED_HOSTS_ENV, raising=False)
    with pytest.raises(ValueError):
        validate_health_endpoint("https://health.internal.example/health/")


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("private.example", "non-public"),
        ("metadata.example", "non-public"),
        ("multi.example", "non-public"),
    ],
)
def test_validate_health_endpoint_rejects_non_public_dns_answers(
    monkeypatch: pytest.MonkeyPatch, host: str, expected: str
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, host)
    with pytest.raises(ValueError, match=expected):
        validate_health_endpoint(f"https://{host}/health/")


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("malformed.example", "invalid address"),
        ("empty.example", "no addresses"),
    ],
)
def test_adversarial_resolver_answers_fail_closed(
    monkeypatch: pytest.MonkeyPatch, host: str, expected: str
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, host)
    with pytest.raises(ValueError, match=expected):
        validate_health_endpoint(f"https://{host}/health/")


def test_ipv6_mapped_metadata_dns_answer_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "mapped-private.example")
    with pytest.raises(ValueError, match="non-public"):
        validate_health_endpoint("https://mapped-private.example/health/")


def test_loopback_dns_answer_requires_explicit_optin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "loopback.example")
    with pytest.raises(ValueError, match="GULA_CONTROL_PLANE_HEALTH_ALLOW_LOOPBACK"):
        validate_health_endpoint("https://loopback.example/health/")
    monkeypatch.setenv(_ALLOW_LOOPBACK_ENV, "true")
    assert (
        validate_health_endpoint("https://loopback.example/health/")
        == "https://loopback.example/health/"
    )


def test_literal_loopback_host_must_resolve_to_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_args, **_kwargs: _fake_addrinfo(80, (_PUBLIC_IP,))
    )
    with pytest.raises(ValueError, match="non-loopback"):
        validate_health_endpoint("http://localhost/health/")


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [
        ("https://[::ffff:10.0.0.5]/health/", "non-public"),
        ("https://[::ffff:127.0.0.1]/health/", "loopback"),
        ("https://[::127.0.0.1]/health/", "loopback"),
    ],
)
def test_ipv4_embedded_in_ipv6_is_validated(
    monkeypatch: pytest.MonkeyPatch, endpoint: str, expected: str
) -> None:
    host = urlsplit(endpoint).hostname
    assert host is not None
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, host)
    with pytest.raises(ValueError, match=expected):
        validate_health_endpoint(endpoint)


def test_public_ipv4_mapped_ipv6_is_allowed_when_allowlisted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoint = "https://[::ffff:93.184.216.34]/health/"
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "::ffff:93.184.216.34")
    assert validate_health_endpoint(endpoint) == endpoint


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("2130706433", "loopback"),
        ("0x7f000001", "loopback"),
        ("017700000001", "loopback"),
        ("127.1", "loopback"),
        ("127.000.000.001", "loopback"),
        ("0x7f.1", "loopback"),
        ("0x7f.0x0.0x0.0x1", "loopback"),
        ("3232235777", "non-public"),
        ("0xc0a80101", "non-public"),
        ("0", "non-public"),
    ],
)
def test_numeric_ipv4_spellings_cannot_bypass_address_validation(
    monkeypatch: pytest.MonkeyPatch, host: str, expected: str
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, host)
    with pytest.raises(ValueError, match=expected):
        validate_health_endpoint(f"https://{host}/health/")


@pytest.mark.parametrize("port", [0, 22, 8080, 8443])
def test_non_loopback_ports_are_restricted(monkeypatch: pytest.MonkeyPatch, port: int) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    with pytest.raises(ValueError, match="ports 80 and 443"):
        validate_health_endpoint(f"https://health.internal.example:{port}/health/")


@pytest.mark.parametrize("port", [80, 443])
def test_non_loopback_accepts_only_narrow_port_set(
    monkeypatch: pytest.MonkeyPatch, port: int
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    endpoint = f"https://health.internal.example:{port}/health/"
    assert validate_health_endpoint(endpoint) == endpoint


@pytest.mark.asyncio
async def test_allowed_health_endpoint_is_fetched_without_redirects(
    fake_client: type[_FakeClient],
) -> None:
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert health.details == {"ok": True}
    assert fake_client.calls == [
        (
            "GET",
            "http://127.0.0.1:8080/health/",
            {
                "headers": {"Accept-Encoding": "identity"},
                "extensions": {},
                "follow_redirects": False,
            },
        )
    ]


@pytest.mark.asyncio
async def test_redirect_response_is_not_followed(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    fake_client.responses = [_FakeStreamResponse(status_code=302, chunks=[b""])]
    aggregator = _aggregator_with_endpoint("https://health.internal.example/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unhealthy"
    assert health.details == {}
    assert len(fake_client.calls) == 1
    assert fake_client.calls[0][2]["follow_redirects"] is False


@pytest.mark.asyncio
async def test_non_loopback_request_is_pinned_to_validated_ip(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    aggregator = _aggregator_with_endpoint("https://health.internal.example/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls == [
        (
            "GET",
            f"https://{_PUBLIC_IP}:443/health/",
            {
                "headers": {
                    "Host": "health.internal.example",
                    "Accept-Encoding": "identity",
                },
                "extensions": {"sni_hostname": "health.internal.example"},
                "follow_redirects": False,
            },
        )
    ]


@pytest.mark.asyncio
async def test_idn_host_uses_ascii_host_header_and_punycode_sni(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "santé.example")
    aggregator = _aggregator_with_endpoint("https://santé.example/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls == [
        (
            "GET",
            f"https://{_PUBLIC_IP}:443/health/",
            {
                "headers": {
                    "Host": "xn--sant-epa.example",
                    "Accept-Encoding": "identity",
                },
                "extensions": {"sni_hostname": "xn--sant-epa.example"},
                "follow_redirects": False,
            },
        )
    ]
    method, url, kwargs = fake_client.calls[0]
    request = httpx.Request(method, url, headers=kwargs["headers"], extensions=kwargs["extensions"])
    assert request.headers["Host"] == "xn--sant-epa.example"
    assert (b"Host", b"xn--sant-epa.example") in request.headers.raw


def test_real_httpx_rejects_unicode_host_header() -> None:
    """Authoritative control: the unfixed raw IDN Host is not wire-encodable."""
    with pytest.raises(UnicodeEncodeError):
        httpx.Request(
            "GET",
            f"https://{_PUBLIC_IP}:443/health/",
            headers={"Host": "santé.example"},
        )


@pytest.mark.asyncio
async def test_idn_host_header_preserves_explicit_port(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "santé.example")
    aggregator = _aggregator_with_endpoint("https://santé.example:443/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls[0][2]["headers"]["Host"] == "xn--sant-epa.example:443"
    method, url, kwargs = fake_client.calls[0]
    request = httpx.Request(method, url, headers=kwargs["headers"], extensions=kwargs["extensions"])
    assert request.headers["Host"] == "xn--sant-epa.example:443"


@pytest.mark.asyncio
async def test_ipv6_host_header_preserves_brackets_and_explicit_port(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    ipv6_host = "2606:4700:0000:0000:0000:0000:0000:0064"
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, ipv6_host)
    aggregator = _aggregator_with_endpoint(f"https://[{ipv6_host}]:443/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls[0][1] == "https://[2606:4700::64]:443/health/"
    assert fake_client.calls[0][2]["headers"]["Host"] == f"[{ipv6_host}]:443"
    method, url, kwargs = fake_client.calls[0]
    request = httpx.Request(method, url, headers=kwargs["headers"])
    assert request.headers["Host"] == f"[{ipv6_host}]:443"


@pytest.mark.asyncio
async def test_localhost_request_uses_validated_loopback_ip(
    fake_client: type[_FakeClient],
) -> None:
    aggregator = _aggregator_with_endpoint("http://localhost:9000/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls == [
        (
            "GET",
            f"http://{_LOOPBACK_IP}:9000/health/",
            {
                "headers": {"Host": "localhost:9000", "Accept-Encoding": "identity"},
                "extensions": {},
                "follow_redirects": False,
            },
        )
    ]


@pytest.mark.asyncio
async def test_later_dns_change_cannot_redirect_pinned_connection(
    fake_client: type[_FakeClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(_ALLOWED_HOSTS_ENV, "health.internal.example")
    answers = [_PUBLIC_IP, _PRIVATE_IP]

    def rotating_dns(*_args: Any, **_kwargs: Any) -> list[tuple[Any, ...]]:
        return _fake_addrinfo(443, (answers.pop(0) if answers else _PRIVATE_IP,))

    monkeypatch.setattr(socket, "getaddrinfo", rotating_dns)
    aggregator = _aggregator_with_endpoint("https://health.internal.example/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert fake_client.calls[0][1] == f"https://{_PUBLIC_IP}:443/health/"


@pytest.mark.asyncio
async def test_oversized_response_fails_closed(fake_client: type[_FakeClient]) -> None:
    half = _MAX_RESPONSE_BYTES // 2
    fake_client.responses = [_FakeStreamResponse(chunks=[b"a" * half, b"a" * (half + 1)])]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert "exceeds" in (health.error or "")
    assert len(fake_client.calls) == 1


@pytest.mark.asyncio
async def test_response_exactly_at_byte_cap_is_accepted(fake_client: type[_FakeClient]) -> None:
    filler = b"a" * (_MAX_RESPONSE_BYTES - 10)
    payload = b'{"ok": "' + filler + b'"}'
    assert len(payload) == _MAX_RESPONSE_BYTES
    fake_client.responses = [_FakeStreamResponse(chunks=[payload[:100], payload[100:]])]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert health.details == {"ok": filler.decode("ascii")}


@pytest.mark.asyncio
async def test_stream_timeout_fails_closed(fake_client: type[_FakeClient]) -> None:
    fake_client.responses = [_FakeStreamResponse(error=httpx.ReadTimeout("read timed out"))]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert "read timed out" in (health.error or "")
    assert len(fake_client.calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectTimeout("connect timed out"),
        httpx.WriteTimeout("write timed out"),
        httpx.PoolTimeout("pool timed out"),
    ],
)
async def test_connection_phase_timeouts_fail_closed(
    fake_client: type[_FakeClient], error: Exception
) -> None:
    fake_client.stream_error = error
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert str(error) in (health.error or "")
    assert len(fake_client.calls) == 1


@pytest.mark.asyncio
async def test_httpx_client_has_explicit_resource_bounds(fake_client: type[_FakeClient]) -> None:
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    await aggregator.check_component("test")

    assert len(fake_client.instances) == 1
    kwargs = fake_client.instances[0].client_kwargs
    assert kwargs["trust_env"] is False
    assert kwargs["follow_redirects"] is False
    timeout = kwargs["timeout"]
    assert (timeout.connect, timeout.read, timeout.write, timeout.pool) == (2.0, 2.0, 2.0, 2.0)
    limits = kwargs["limits"]
    assert limits.max_connections == 1
    assert limits.max_keepalive_connections == 0


@pytest.mark.asyncio
async def test_body_is_read_as_bounded_raw_chunks(fake_client: type[_FakeClient]) -> None:
    response = _FakeStreamResponse(chunks=[b'{"ok":', b"true}"])
    fake_client.responses = [response]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert response.raw_chunk_sizes == [_STREAM_CHUNK_BYTES]


@pytest.mark.asyncio
async def test_compressed_body_fails_closed(fake_client: type[_FakeClient]) -> None:
    fake_client.responses = [_FakeStreamResponse(chunks=[gzip.compress(b'{"ok": true}')])]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert health.details == {}


@pytest.mark.asyncio
async def test_small_json_body_is_parsed_like_httpx_json(fake_client: type[_FakeClient]) -> None:
    fake_client.responses = [_FakeStreamResponse(chunks=[b'{"ok":', b"true}"])]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert health.details == {"ok": True}


@pytest.mark.asyncio
async def test_invalid_json_fails_closed(fake_client: type[_FakeClient]) -> None:
    fake_client.responses = [_FakeStreamResponse(chunks=[b"not-json"])]
    aggregator = _aggregator_with_endpoint("http://127.0.0.1:8080/health/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert isinstance(health.details, dict)
    assert health.details == {}


@pytest.mark.asyncio
async def test_disallowed_health_endpoint_never_issues_request(
    fake_client: type[_FakeClient],
) -> None:
    aggregator = _aggregator_with_endpoint("https://169.254.169.254/latest/meta-data/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert "GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS" in (health.error or "")
    assert fake_client.calls == []
    assert fake_client.instances == []
