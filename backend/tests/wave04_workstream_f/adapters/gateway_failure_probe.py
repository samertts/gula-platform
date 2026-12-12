"""Synthetic fault probe for canonical gateway primitives.

SEMANTICS: ``IN_MEMORY_SYNTHETIC_FAULT``.

The probe drives canonical circuit breaker, rate limiter, router, request
validator and health-router primitives from ``app.kernel.gateway`` plus the
canonical shared notification circuit primitive. It never constructs an HTTP
client, opens a socket or calls a deployment endpoint. Synthetic handlers fail
only inside this process.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.kernel.gateway.circuit_breaker import CircuitBreaker, CircuitState
from app.kernel.gateway.health_routing import HealthRouter
from app.kernel.gateway.rate_limiting import RateLimiter
from app.kernel.gateway.routing import InternalRouter, Route
from app.kernel.gateway.validation import RequestValidator

from shared.circuit_breaker import CircuitBreaker as SharedCircuitBreaker
from shared.circuit_breaker import CircuitState as SharedCircuitState

SEMANTICS = "IN_MEMORY_SYNTHETIC_FAULT"
SERVICE = "SYN-W04F-SERVICE"


class SyntheticGatewayFault(RuntimeError):
    """Deterministic in-process failure used to exercise canonical breakers."""


@dataclass
class Invocation:
    operation: str
    outcome: str
    detail: str = ""


class GatewayFailureProbe:
    """Canonical primitives with explicit, labelled synthetic faults."""

    def __init__(self, *, failure_threshold: int = 2) -> None:
        self.breaker = CircuitBreaker(
            name=SERVICE,
            failure_threshold=failure_threshold,
            recovery_timeout=30.0,
        )
        self.shared_breaker = SharedCircuitBreaker(
            name="SYN-W04F-NOTIFICATION",
            failure_threshold=2,
            recovery_timeout=30.0,
        )
        self.rate_limiter = RateLimiter()
        self.router = InternalRouter()
        self.validator = RequestValidator()
        self.health = HealthRouter()
        self.invocations: list[Invocation] = []
        self.handler_calls = 0
        self.retry_count = 0
        self.health.register("synthetic-downstream", self._healthy_downstream)

    @staticmethod
    def _healthy_downstream() -> dict[str, str]:
        return {"status": "SYNTHETIC_OK"}

    def register_route(
        self,
        path: str,
        handler: Callable[[dict[str, Any]], str],
        *,
        method: str = "GET",
        validator: Callable[[dict[str, Any]], bool] | None = None,
    ) -> None:
        self.router.register(Route(path=path, method=method, handler=handler, service=SERVICE))
        if validator is not None:
            self.validator.register(path, validator)

    def set_rate_limit(self, path: str, max_requests: int, window_seconds: int = 60) -> None:
        self.rate_limiter.set_limit(path, max_requests, window_seconds)

    def guarded_call(
        self,
        path: str,
        request: dict[str, Any],
        *,
        method: str = "GET",
        retry_safe: bool = False,
        attempts: int = 2,
    ) -> str:
        """Canonical short-circuit/validation/route path; no network involved."""
        if not self.breaker.can_proceed():
            self.invocations.append(Invocation(path, "short_circuited", "circuit is open"))
            raise SyntheticGatewayFault("synthetic circuit breaker is open")
        if not self.rate_limiter.check(path):
            self.invocations.append(Invocation(path, "rate_limited", "synthetic quota exhausted"))
            raise SyntheticGatewayFault("synthetic rate limit exceeded")
        if not self.validator.validate(path, request):
            self.invocations.append(
                Invocation(path, "rejected", "synthetic validator denied request")
            )
            raise SyntheticGatewayFault("synthetic request validation failed")
        route = self.router.match(path, method)
        if route is None:
            self.invocations.append(Invocation(path, "not_found", "no synthetic route"))
            raise SyntheticGatewayFault("synthetic route not found")

        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                result = route.handler(request)
            except SyntheticGatewayFault as exc:
                last_error = exc
                self.breaker.record_failure()
                self.invocations.append(Invocation(path, "failed", f"attempt {attempt + 1}: {exc}"))
                if not retry_safe or attempt + 1 >= attempts:
                    break
                self.retry_count += 1
                continue
            self.handler_calls += 1
            self.breaker.record_success()
            self.invocations.append(Invocation(path, "succeeded", f"attempt {attempt + 1}"))
            return result
        assert last_error is not None
        raise last_error

    def notification_call(self, send: Callable[[], bool]) -> bool:
        """Drive canonical shared breaker with a synthetic notification result."""
        if not self.shared_breaker.allow_request():
            self.invocations.append(
                Invocation("notification", "short_circuited", "shared circuit open")
            )
            return False
        ok = send()
        if not ok:
            self.shared_breaker.record_failure()
            self.invocations.append(
                Invocation("notification", "failed", "synthetic sender failure")
            )
            return False
        self.shared_breaker.record_success()
        self.invocations.append(Invocation("notification", "succeeded", "synthetic sender success"))
        return True

    def force_recovery_window(self) -> None:
        """Advance only the synthetic clock relative to the canonical timeout."""
        self.breaker.last_failure_time = time.time() - self.breaker.recovery_timeout - 1.0

    def assert_open(self) -> None:
        assert self.breaker.state is CircuitState.OPEN

    def assert_half_open_after_recovery(self) -> None:
        assert self.breaker.can_proceed() is True
        assert self.breaker.state is CircuitState.HALF_OPEN

    def assert_closed(self) -> None:
        assert self.breaker.state is CircuitState.CLOSED

    def assert_short_circuited(self, path: str) -> None:
        assert any(
            item.operation == path and item.outcome == "short_circuited"
            for item in self.invocations
        )

    def assert_retry_safe(self) -> None:
        assert self.retry_count == 1
        assert any(item.outcome == "succeeded" for item in self.invocations)
        assert self.handler_calls == 1

    def assert_shared_breaker_open(self) -> None:
        assert self.shared_breaker.state == SharedCircuitState.OPEN

    def health_snapshot(self) -> dict[str, dict]:
        return self.health.check_all()

    @property
    def outcomes(self) -> tuple[str, ...]:
        return tuple(item.outcome for item in self.invocations)
