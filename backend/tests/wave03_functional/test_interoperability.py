"""Wave 03 slice 7/8 — Interoperability.

Synthetic adapter end-to-end evidence using the canonical AdapterBase,
TrustDomain manifest, InteropPrincipal, audit-event shape, circuit breaker and
read-only synthetic FHIR exchange. Authorization is evaluated by the canonical
AuthorizationService before adapter calls. Every InteropAuditEvent emitted by
the adapter workflow is bridged into the canonical kernel bus and store; no
outbox payload is invented as a bus event. No institutional endpoint, JWS/JWE
key, network call, real record or government integration is involved.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest
from app.integration.fhir_r4_exchange import (
    FHIRContractError,
    FHIRExchangeBlocked,
    SyntheticFHIRReadOnlyExchange,
    synthetic_bundle,
    validate_synthetic_bundle,
)
from app.interoperability import (
    AdapterBase,
    AdapterContext,
    AdapterResult,
    CircuitBreaker,
    CircuitState,
    InstitutionType,
    InteropAuditDisposition,
    InteropAuditEvent,
    InteropPrincipal,
    InteropRole,
    TenancyMode,
    TrustDomain,
    validate_manifest,
)
from app.interoperability.adapter_base import AdapterHealth, AdapterStatus, CapabilityDenied

from tests.wave03_functional.support import (
    INTEROP_FHIR_READ,
    INTEROP_OBSERVATION_RECEIVE,
    CanonicalAuthorizationDenied,
    assert_canonical_auth_audited,
    foreign_principal_id,
    publish_interop_audit_event,
)

LAB_A = "SYN-LAB-W03-A"
LAB_B = "SYN-LAB-W03-B"
DOMAIN_ID = "SYN-DOM-W03-LAB"


class SyntheticInteropAdapter(AdapterBase):
    """Test-local leaf adapter; all policy primitives come from ``app``."""

    def __init__(self, domain: TrustDomain, bus: Any) -> None:
        super().__init__(name="SYN-ADAPTER-W03-LAB", domain=domain)
        self._bus = bus
        self._exchange = SyntheticFHIRReadOnlyExchange(enabled=True)
        self._breaker = CircuitBreaker(open_threshold_failures=1, clock=lambda: 1_767_000_000.0)
        self._outbox: list[dict[str, str]] = []
        self.audit_events: list[InteropAuditEvent] = []

    @staticmethod
    def _digest(value: Any) -> str:
        material = json.dumps(value, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(material).hexdigest()

    def _emit(
        self,
        *,
        direction: str,
        context: AdapterContext,
        operation: str,
        disposition: InteropAuditDisposition,
        inputs: Mapping[str, Any],
        outputs: Mapping[str, Any],
        error_class: str | None = None,
    ) -> InteropAuditEvent:
        event = InteropAuditEvent(
            direction=direction,
            domain_id=self.domain.domain_id,
            operation=operation,
            request_id=context.request_id or "SYN-REQUEST-W03-UNSET",
            inputs_hash=self._digest(inputs),
            outputs_hash=self._digest(outputs),
            disposition=disposition,
            lab_id=context.lab_id,
            peer_subject=context.principal.peer_subject,
            occurred_at=1_767_000_006.0 + len(self.audit_events),
            error_class=error_class,
            extra_tags=(("tenant_id", context.lab_id or ""), ("synthetic", "true")),
        )
        self.audit_events.append(event)
        publish_interop_audit_event(
            self._bus,
            source_event=event,
            tenant_id=context.lab_id or LAB_A,
        )
        return event

    def _failure(
        self,
        *,
        direction: str,
        context: AdapterContext,
        operation: str,
        error_class: str,
        disposition: InteropAuditDisposition,
        payload: Mapping[str, Any],
    ) -> AdapterResult:
        audit = self._emit(
            direction=direction,
            context=context,
            operation=operation,
            disposition=disposition,
            inputs=payload,
            outputs={"error_class": error_class},
            error_class=error_class,
        )
        return AdapterResult(ok=False, error_class=error_class, audit_event=audit)

    async def health(self) -> AdapterHealth:
        return AdapterHealth(status=AdapterStatus.OK, detail="synthetic-only adapter")

    async def call_outbound(
        self,
        operation: str,
        payload: Mapping[str, Any],
        context: AdapterContext,
    ) -> AdapterResult:
        try:
            self.check_capability(operation)
        except CapabilityDenied:
            return self._failure(
                direction="outbound",
                context=context,
                operation=operation,
                error_class="capability_denied",
                disposition=InteropAuditDisposition.CAPABILITY_DENIED,
                payload=payload,
            )

        if context.principal.role != InteropRole.READER or not context.principal.has_permission(
            operation
        ):
            return self._failure(
                direction="outbound",
                context=context,
                operation=operation,
                error_class="authorization_denied",
                disposition=InteropAuditDisposition.CAPABILITY_DENIED,
                payload=payload,
            )

        if context.lab_id != LAB_A:
            return self._failure(
                direction="outbound",
                context=context,
                operation=operation,
                error_class="tenant_mismatch",
                disposition=InteropAuditDisposition.FAILURE,
                payload=payload,
            )

        if not self._breaker.allows():
            return self._failure(
                direction="outbound",
                context=context,
                operation=operation,
                error_class="circuit_open",
                disposition=InteropAuditDisposition.CIRCUIT_OPEN,
                payload=payload,
            )

        try:
            bundle = self._exchange.read_bundle(
                resource_type=str(payload["resource_type"]),
                resource_id=str(payload["resource_id"]),
            )
        except (FHIRContractError, FHIRExchangeBlocked, KeyError) as exc:
            self._breaker.record_failure()
            return self._failure(
                direction="outbound",
                context=context,
                operation=operation,
                error_class=type(exc).__name__,
                disposition=InteropAuditDisposition.FAILURE,
                payload=payload,
            )

        self._breaker.record_success()
        output = {"resource_ids": [entry["resource"]["id"] for entry in bundle["entry"]]}
        self._outbox.append(
            {
                "request_id": context.request_id or "",
                "operation": operation,
                "resource_id": str(payload["resource_id"]),
                "lab_id": context.lab_id or "",
            }
        )
        audit = self._emit(
            direction="outbound",
            context=context,
            operation=operation,
            disposition=InteropAuditDisposition.SUCCESS,
            inputs=payload,
            outputs=output,
        )
        return AdapterResult(ok=True, payload=output, audit_event=audit)

    async def handle_inbound(
        self,
        operation: str,
        payload: Mapping[str, Any],
        context: AdapterContext,
    ) -> AdapterResult:
        try:
            self.check_capability(operation)
        except CapabilityDenied:
            return self._failure(
                direction="inbound",
                context=context,
                operation=operation,
                error_class="capability_denied",
                disposition=InteropAuditDisposition.CAPABILITY_DENIED,
                payload=payload,
            )
        if context.lab_id != LAB_A:
            return self._failure(
                direction="inbound",
                context=context,
                operation=operation,
                error_class="tenant_mismatch",
                disposition=InteropAuditDisposition.FAILURE,
                payload=payload,
            )
        output = {"accepted": True}
        audit = self._emit(
            direction="inbound",
            context=context,
            operation=operation,
            disposition=InteropAuditDisposition.SUCCESS,
            inputs=payload,
            outputs=output,
        )
        return AdapterResult(ok=True, payload=output, audit_event=audit)

    async def replay_outbox(self) -> int:
        """Drain the adapter outbox without inventing kernel-bus events."""
        delivered = len(self._outbox)
        self._outbox.clear()
        return delivered

    @property
    def outbox(self) -> tuple[dict[str, str], ...]:
        return tuple(self._outbox)


async def test_interoperability_synthetic_slice(canonical_authorization, wave03_event_bus) -> None:
    guard = canonical_authorization
    bus, received = wave03_event_bus
    domain = TrustDomain(
        domain_id=DOMAIN_ID,
        name="Synthetic Wave 03 laboratory link",
        institution_type=InstitutionType.LAB,
        tenancy_mode=TenancyMode.SINGLE_TENANT_PROXY,
        allowed_operations=frozenset({INTEROP_FHIR_READ, INTEROP_OBSERVATION_RECEIVE}),
        data_classes_in=frozenset({"synthetic_observation"}),
        data_classes_out=frozenset({"synthetic_observation"}),
        audit_topic="synthetic.interop.audit",
    )
    validate_manifest(domain)
    adapter = SyntheticInteropAdapter(domain, bus)

    bundle = synthetic_bundle()
    assert validate_synthetic_bundle(bundle) == []
    payload = {"resource_type": "Bundle", "resource_id": bundle["id"]}
    principal = InteropPrincipal(
        domain_id=DOMAIN_ID,
        peer_subject="SYN-PEER-W03-0001",
        role=InteropRole.READER,
        permissions=frozenset({INTEROP_FHIR_READ}),
        operation=INTEROP_FHIR_READ,
        lab_id=LAB_A,
        request_id="SYN-REQ-W03-INT-0001",
    )
    context = AdapterContext(
        principal=principal,
        request_id="SYN-REQ-W03-INT-0001",
        operation=INTEROP_FHIR_READ,
        lab_id=LAB_A,
        extra={"tenant_id": LAB_A},
    )

    # Canonical authorization is enforced before the adapter is invoked.
    audit_count_before_denials = len(adapter.audit_events)
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id="",
            permission=INTEROP_FHIR_READ,
            resource_id=str(payload["resource_id"]),
        )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=INTEROP_FHIR_READ,
            resource_id=str(payload["resource_id"]),
        )
    assert len(adapter.audit_events) == audit_count_before_denials

    # Authorized end-to-end read of canonical synthetic FHIR data.
    await guard.authorize(
        permission=INTEROP_FHIR_READ,
        resource_id=str(payload["resource_id"]),
    )
    result = await adapter.call_outbound(INTEROP_FHIR_READ, payload, context)
    assert result.ok is True
    assert result.error_class is None
    assert result.audit_event is not None
    assert result.audit_event.disposition is InteropAuditDisposition.SUCCESS
    assert result.payload is not None
    assert len(result.payload["resource_ids"]) == len(bundle["entry"])
    assert adapter.outbox == (
        {
            "request_id": "SYN-REQ-W03-INT-0001",
            "operation": INTEROP_FHIR_READ,
            "resource_id": "synthetic-bundle-001",
            "lab_id": LAB_A,
        },
    )

    # Adapter authorization negative: a principal without the operation
    # permission is denied with an audit event before the exchange is touched.
    unauthorized = replace(principal, permissions=frozenset(), request_id="SYN-REQ-W03-INT-0002")
    unauthorized_context = replace(
        context, principal=unauthorized, request_id=unauthorized.request_id
    )
    denied = await adapter.call_outbound(INTEROP_FHIR_READ, payload, unauthorized_context)
    assert denied.ok is False
    assert denied.error_class == "authorization_denied"
    assert denied.audit_event is not None
    assert denied.audit_event.disposition is InteropAuditDisposition.CAPABILITY_DENIED
    assert len(adapter.outbox) == 1

    # Capability negative: an operation outside the manifest fails closed.
    capability_denied = await adapter.call_outbound("synthetic.fhir.write", payload, context)
    assert capability_denied.ok is False
    assert capability_denied.error_class == "capability_denied"

    # Tenant isolation: a known synthetic id from another institution cannot
    # read this adapter's data.
    foreign_context = replace(context, lab_id=LAB_B, request_id="SYN-REQ-W03-INT-0003")
    foreign = await adapter.call_outbound(INTEROP_FHIR_READ, payload, foreign_context)
    assert foreign.ok is False
    assert foreign.error_class == "tenant_mismatch"
    assert len(adapter.outbox) == 1

    # Failure handling: a missing synthetic resource opens the canonical
    # circuit breaker, and the next call is short-circuited.
    bad_payload = {"resource_type": "Bundle", "resource_id": "synthetic-bundle-missing"}
    failed = await adapter.call_outbound(INTEROP_FHIR_READ, bad_payload, context)
    assert failed.ok is False
    assert failed.error_class == "KeyError"
    assert adapter._breaker.state is CircuitState.OPEN
    short_circuited = await adapter.call_outbound(INTEROP_FHIR_READ, payload, context)
    assert short_circuited.ok is False
    assert short_circuited.error_class == "circuit_open"
    assert short_circuited.audit_event is not None
    assert short_circuited.audit_event.disposition is InteropAuditDisposition.CIRCUIT_OPEN
    assert len(adapter.outbox) == 1

    # Inbound evidence uses only synthetic payload hashes.
    await guard.authorize(
        permission=INTEROP_OBSERVATION_RECEIVE,
        resource_id="synthetic-observation-001",
    )
    inbound = await adapter.handle_inbound(
        INTEROP_OBSERVATION_RECEIVE,
        {"resource_id": "synthetic-observation-001"},
        replace(context, request_id="SYN-REQ-W03-INT-0004"),
    )
    assert inbound.ok is True
    assert inbound.audit_event is not None
    assert inbound.audit_event.direction == "inbound"

    # Outbox drain changes only the adapter queue; it emits no synthetic event.
    assert await adapter.replay_outbox() == 1
    assert adapter.outbox == ()

    # Every kernel event was bridged from an actual adapter audit emission.
    assert len(received) == len(adapter.audit_events) == 7
    assert bus.store.count() == 7
    assert [event.tenant_id for event in received] == [
        LAB_A,
        LAB_A,
        LAB_A,
        LAB_B,
        LAB_A,
        LAB_A,
        LAB_A,
    ]
    assert all(event.data["tenant_id"] == event.tenant_id for event in received)
    assert {event.data["subject"] for event in received} == {
        item.subject for item in adapter.audit_events
    }
    assert "synthetic-result" not in repr(adapter.audit_events)

    # Audit assertion: every outcome has opaque hashes; no clinical body is
    # recorded in the audit events or in the bridged kernel events.
    dispositions = {event.disposition for event in adapter.audit_events}
    assert {
        InteropAuditDisposition.SUCCESS,
        InteropAuditDisposition.CAPABILITY_DENIED,
        InteropAuditDisposition.FAILURE,
        InteropAuditDisposition.CIRCUIT_OPEN,
    } <= dispositions
    assert all(event.inputs_hash and event.outputs_hash for event in adapter.audit_events)
    assert all(event.domain_id == DOMAIN_ID for event in adapter.audit_events)
    assert all(event.data["inputs_hash"] for event in received)
    assert_canonical_auth_audited(guard.audit, allow=True, deny=True)
