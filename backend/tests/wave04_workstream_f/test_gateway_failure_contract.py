"""Canonical gateway failure primitives under labelled synthetic faults.

No API gateway client, HTTP transport, service endpoint or notification sender
is contacted. Failures are raised by in-process synthetic handlers and observed
through canonical kernel/shared circuit breakers, rate limiter and router.
"""

from __future__ import annotations

import pytest

from .adapters.gateway_failure_probe import GatewayFailureProbe, SyntheticGatewayFault


def test_repeated_synthetic_fault_opens_breaker_and_short_circuits() -> None:
    probe = GatewayFailureProbe(failure_threshold=2)
    probe.register_route(
        "/synthetic/lab",
        lambda _request: (_ for _ in ()).throw(SyntheticGatewayFault("downstream unavailable")),
    )

    for _ in range(2):
        with pytest.raises(SyntheticGatewayFault, match="downstream"):
            probe.guarded_call("/synthetic/lab", {})

    with pytest.raises(SyntheticGatewayFault, match="circuit"):
        probe.guarded_call("/synthetic/lab", {})
    probe.assert_open()
    probe.assert_short_circuited("/synthetic/lab")
    assert probe.outcomes.count("failed") == 2


def test_half_open_success_closes_breaker() -> None:
    probe = GatewayFailureProbe(failure_threshold=1)
    probe.register_route(
        "/synthetic/lab",
        lambda _request: (_ for _ in ()).throw(SyntheticGatewayFault("downstream unavailable")),
    )

    with pytest.raises(SyntheticGatewayFault):
        probe.guarded_call("/synthetic/lab", {})
    probe.assert_open()

    probe.force_recovery_window()
    probe.assert_half_open_after_recovery()
    probe.register_route("/synthetic/recovered", lambda request: "SYN-W04F-OK")
    assert probe.guarded_call("/synthetic/recovered", {}) == "SYN-W04F-OK"
    probe.assert_closed()


def test_rate_limit_validation_and_routing_fail_closed() -> None:
    probe = GatewayFailureProbe()
    probe.register_route(
        "/synthetic/guarded",
        lambda _request: "SYN-W04F-OK",
        validator=lambda request: request.get("tenant_id") == "SYN-W04F-0001",
    )
    probe.set_rate_limit("/synthetic/guarded", max_requests=1)

    assert probe.guarded_call("/synthetic/guarded", {"tenant_id": "SYN-W04F-0001"}) == "SYN-W04F-OK"
    with pytest.raises(SyntheticGatewayFault, match="rate limit"):
        probe.guarded_call("/synthetic/guarded", {"tenant_id": "SYN-W04F-0001"})
    with pytest.raises(SyntheticGatewayFault, match="route"):
        probe.guarded_call("/synthetic/missing", {})
    assert "rate_limited" in probe.outcomes
    assert "not_found" in probe.outcomes


def test_request_validator_denial_short_circuits_handler() -> None:
    probe = GatewayFailureProbe()
    calls = 0

    def handler(_request: dict) -> str:
        nonlocal calls
        calls += 1
        return "SYN-W04F-OK"

    probe.register_route("/synthetic/validated", handler, validator=lambda _request: False)
    with pytest.raises(SyntheticGatewayFault, match="validation"):
        probe.guarded_call("/synthetic/validated", {})

    assert calls == 0
    assert "rejected" in probe.outcomes
    probe.assert_closed()


def test_retry_safe_operation_recovers_after_one_transient_fault() -> None:
    probe = GatewayFailureProbe()
    attempts = 0

    def handler(_request: dict) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise SyntheticGatewayFault("transient synthetic fault")
        return "SYN-W04F-OK"

    probe.register_route("/synthetic/retry", handler)
    result = probe.guarded_call("/synthetic/retry", {}, retry_safe=True, attempts=2)

    assert result == "SYN-W04F-OK"
    assert attempts == 2
    probe.assert_retry_safe()
    probe.assert_closed()


def test_notification_boundary_uses_canonical_shared_breaker() -> None:
    probe = GatewayFailureProbe()
    assert probe.notification_call(lambda: False) is False
    assert probe.notification_call(lambda: False) is False
    assert probe.notification_call(lambda: True) is False
    probe.assert_shared_breaker_open()
    assert "short_circuited" in probe.outcomes
    assert probe.health_snapshot()["synthetic-downstream"]["healthy"] is True
