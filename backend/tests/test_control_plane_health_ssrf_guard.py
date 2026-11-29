"""SSRF regression tests for control-plane component health checks.

All HTTP interactions are faked; these tests never open a network connection.
"""
from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
from app.control_plane.registry.health import HealthAggregator, validate_health_endpoint


class _FakeResponse:
    is_success = True
    content = b"{}"

    @staticmethod
    def json() -> dict[str, bool]:
        return {"ok": True}


class _FakeClient:
    calls: list[tuple[str, dict[str, object]]] = []

    def __init__(self, **kwargs: object) -> None:
        self.client_kwargs = kwargs

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False

    async def get(self, url: str, **kwargs: object) -> _FakeResponse:
        self.calls.append((url, kwargs))
        return _FakeResponse()


@pytest.fixture
def fake_client(monkeypatch: pytest.MonkeyPatch) -> type[_FakeClient]:
    _FakeClient.calls = []
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    return _FakeClient


def _aggregator_with_endpoint(endpoint: str) -> HealthAggregator:
    registry = SimpleNamespace(get=lambda _name: SimpleNamespace(health_endpoint=endpoint))
    return HealthAggregator(registry)  # type: ignore[arg-type]


def test_validate_health_endpoint_accepts_loopback_http() -> None:
    assert validate_health_endpoint("http://127.0.0.1:8080/health/") == "http://127.0.0.1:8080/health/"


def test_validate_health_endpoint_accepts_ipv6_loopback() -> None:
    assert validate_health_endpoint("http://[::1]:8080/health/") == "http://[::1]:8080/health/"


def test_validate_health_endpoint_accepts_configured_https_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS", " health.internal.example , other.example ")
    assert validate_health_endpoint("https://health.internal.example/health/") == "https://health.internal.example/health/"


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
    monkeypatch.setenv("GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS", "health.internal.example")
    with pytest.raises(ValueError):
        validate_health_endpoint("http://health.internal.example/health/")


def test_validate_health_endpoint_fails_closed_without_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS", raising=False)
    with pytest.raises(ValueError):
        validate_health_endpoint("https://health.internal.example/health/")


@pytest.mark.asyncio
async def test_allowed_health_endpoint_is_fetched_without_redirects(fake_client: type[_FakeClient]) -> None:
    aggregator = _aggregator_with_endpoint("http://localhost:9000/health/")

    health = await aggregator.check_component("test")

    assert health.status == "healthy"
    assert health.details == {"ok": True}
    assert fake_client.calls == [("http://localhost:9000/health/", {"follow_redirects": False})]


@pytest.mark.asyncio
async def test_disallowed_health_endpoint_never_issues_request(fake_client: type[_FakeClient]) -> None:
    aggregator = _aggregator_with_endpoint("https://169.254.169.254/latest/meta-data/")

    health = await aggregator.check_component("test")

    assert health.status == "unreachable"
    assert "GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS" in (health.error or "")
    assert fake_client.calls == []
