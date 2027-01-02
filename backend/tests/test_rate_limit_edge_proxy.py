from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from starlette.datastructures import Headers
from starlette.requests import Request

import app.config as config
from app.security.rate_limit import get_client_ip


def _request(remote_ip: str, headers: dict[str, str]) -> Request:
    mock = SimpleNamespace(
        client=SimpleNamespace(host=remote_ip),
        headers=Headers(headers),
    )
    return cast(Request, mock)


def test_edge_ip_requires_the_shared_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        config,
        "EDGE_PROXY_SECRET",
        "a-valid-test-edge-secret-that-is-long-enough",
    )
    request = _request(
        "104.16.1.1",
        {"x-gula-client-ip": "8.8.8.8"},
    )

    assert get_client_ip(request) == "104.16.1.1"


def test_valid_edge_secret_allows_cloudflare_client_ip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "a-valid-test-edge-secret-that-is-long-enough"
    monkeypatch.setattr(config, "EDGE_PROXY_SECRET", secret)
    request = _request(
        "104.16.1.1",
        {
            "x-gula-edge-token": secret,
            "x-gula-client-ip": "8.8.8.8",
        },
    )

    assert get_client_ip(request) == "8.8.8.8"


def test_invalid_edge_secret_cannot_spoof_client_ip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        config,
        "EDGE_PROXY_SECRET",
        "a-valid-test-edge-secret-that-is-long-enough",
    )
    request = _request(
        "104.16.1.1",
        {
            "x-gula-edge-token": "wrong-secret",
            "x-gula-client-ip": "8.8.8.8",
        },
    )

    assert get_client_ip(request) == "104.16.1.1"


def test_invalid_edge_client_ip_falls_back_to_direct_peer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "a-valid-test-edge-secret-that-is-long-enough"
    monkeypatch.setattr(config, "EDGE_PROXY_SECRET", secret)
    request = _request(
        "104.16.1.1",
        {
            "x-gula-edge-token": secret,
            "x-gula-client-ip": "not-an-ip",
        },
    )

    assert get_client_ip(request) == "104.16.1.1"


def test_private_reverse_proxy_headers_remain_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "EDGE_PROXY_SECRET", "")
    request = _request(
        "10.0.0.5",
        {"x-real-ip": "8.8.4.4"},
    )

    assert get_client_ip(request) == "8.8.4.4"
