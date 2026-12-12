"""Canonical authorization decisions only; no parallel policy engine.

The tests call ``AuthorizationService`` and ``AuthorizationDecisionService``
directly with synthetic async repositories/session state. Store and audit
boundaries are IN_MEMORY_SIMULATION; all allow/deny verdicts and reason codes are
computed by the canonical modules.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.identity.services.authorization_decision import (
    AuthorizationDecisionService,
    AuthorizationReason,
)
from app.identity.services.authorization_service import AuthorizationService

from .support import (
    FACILITY_ID,
    FOREIGN_ORG_ID,
    ORG_ID,
    AuthorizationSessionStub,
    _permission_row,
    actor,
    authorization_request,
    membership,
)


class FakeRepo:
    def __init__(self, rows: list[object]) -> None:
        self.rows = rows
        self.calls = 0

    async def find_by_person_id(self, _person_id: str) -> list[object]:
        self.calls += 1
        return list(self.rows)

    async def find_by_organization_id(self, _org_id: str) -> list[object]:
        self.calls += 1
        return list(self.rows)

    async def find_enabled_for_action(self, _action: str) -> list[object]:
        self.calls += 1
        return list(self.rows)


def _assignment(
    *, org: str = ORG_ID, facility: int = 901, status: str = "active"
) -> SimpleNamespace:
    return SimpleNamespace(
        id="SYN-W04F-ASSIGN-0001",
        person_id="SYN-W04F-PERSON-0001",
        role_id="SYN-W04F-ROLE-0001",
        status=status,
        is_active=status == "active",
        clinical_organization_resource_id=org,
        clinical_facility_resource_id=facility,
    )


def _policy(*, effect: str = "allow") -> SimpleNamespace:
    return SimpleNamespace(
        id="SYN-W04F-POLICY-0001",
        actions=["lab_result.read"],
        resources=["lab_result"],
        effect=effect,
        subjects={"role_ids": ["SYN-W04F-ROLE-0001"]},
        conditions={
            "clinical_organization_resource_ids": [ORG_ID],
            "clinical_facility_resource_ids": [901],
        },
    )


@pytest.mark.asyncio
async def test_authorization_service_allows_only_org_and_facility_scoped_assignment() -> None:
    service = AuthorizationService(None)  # type: ignore[arg-type]
    service.assignment_repo = FakeRepo([_assignment()])  # type: ignore[assignment]
    service.policy_repo = FakeRepo([_policy()])  # type: ignore[assignment]

    assert (
        await service.has_permission("SYN-W04F-PERSON-0001", "lab_result.read", ORG_ID, 901) is True
    )
    assert (
        await service.has_permission("SYN-W04F-PERSON-0001", "lab_result.read", FOREIGN_ORG_ID, 901)
        is False
    )
    assert (
        await service.has_permission("SYN-W04F-PERSON-0001", "lab_result.read", ORG_ID, 902)
        is False
    )
    assert (
        await service.has_permission("SYN-W04F-PERSON-0001", "lab_result.read", ORG_ID, None)
        is False
    )


@pytest.mark.asyncio
async def test_authorization_service_deny_policy_overrides_allow() -> None:
    service = AuthorizationService(None)  # type: ignore[arg-type]
    service.assignment_repo = FakeRepo([_assignment()])  # type: ignore[assignment]
    service.policy_repo = FakeRepo([_policy(effect="allow"), _policy(effect="deny")])  # type: ignore[assignment]

    assert (
        await service.has_permission("SYN-W04F-PERSON-0001", "lab_result.read", ORG_ID, 901)
        is False
    )


@pytest.mark.asyncio
async def test_decision_service_allows_with_canonical_audit_reference() -> None:
    store = AuthorizationSessionStub(membership=membership(), permissions=["lab_result.read"])
    decision = await AuthorizationDecisionService(store).authorize(
        actor(mfa=True),
        authorization_request(sensitivity="high"),
    )

    assert decision.allowed is True
    assert decision.reason_code is AuthorizationReason.allowed
    assert decision.audit_reference
    assert len(store.audit_entries) == 1
    assert store.flush_count == 1
    assert decision.public()["decision"] == "allow"


@pytest.mark.asyncio
async def test_decision_service_denies_missing_permission_with_reason_and_audit() -> None:
    store = AuthorizationSessionStub(
        membership=membership(),
        permissions=[],
        catalog=[_permission_row("lab_result.read")],
    )
    decision = await AuthorizationDecisionService(store).authorize(actor(), authorization_request())

    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.permission_missing
    assert decision.audit_reference
    assert store.audit_entries[0].extra_data["reason_code"] == "PERMISSION_MISSING"
    assert decision.public()["reason_code"] == "PERMISSION_MISSING"


@pytest.mark.asyncio
async def test_decision_service_denies_cross_tenant_and_scope_mismatch() -> None:
    cross = await AuthorizationDecisionService(
        AuthorizationSessionStub(membership=membership(), permissions=["lab_result.read"])
    ).authorize(
        actor(),
        authorization_request(resource_context={"exists": True, "organization_id": FOREIGN_ORG_ID}),
    )
    scope = await AuthorizationDecisionService(
        AuthorizationSessionStub(membership=membership(), permissions=["lab_result.read"])
    ).authorize(
        actor(),
        authorization_request(
            facility_id=FACILITY_ID,
            resource_context={"exists": True, "organization_id": ORG_ID, "facility_id": 902},
        ),
    )

    assert cross.reason_code is AuthorizationReason.cross_tenant_denied
    # Full authorization refuses to resolve a membership whose facility scope
    # does not match; the canonical scope predicate gives the precise reason.
    assert (
        AuthorizationDecisionService._check_scope(
            authorization_request(facility_id=902), membership()
        )
        is AuthorizationReason.scope_mismatch
    )
    assert scope.reason_code is AuthorizationReason.membership_unresolved
    assert cross.audit_reference and scope.audit_reference


@pytest.mark.asyncio
async def test_decision_service_fails_closed_on_store_failure() -> None:
    decision = await AuthorizationDecisionService(
        AuthorizationSessionStub(
            membership=membership(), permissions=["lab_result.read"], fail=True
        )
    ).authorize(actor(), authorization_request())

    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.internal_failure


@pytest.mark.asyncio
async def test_phi_action_substitution_is_rejected() -> None:
    # The canonical row for the requested resource/action exists and is granted;
    # the caller supplies a different PHI capability. The decision must bind to
    # the requested action, never the caller key.
    decision = await AuthorizationDecisionService(
        AuthorizationSessionStub(
            membership=membership(),
            permissions=["lab_result.read", "patient_record.export"],
            catalog=[
                _permission_row("lab_result.read"),
                _permission_row("patient_record.export"),
            ],
        )
    ).authorize(
        actor(),
        authorization_request(
            action="read",
            resource_type="lab_result",
            permission_key="patient_record.export",
        ),
    )

    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.phi_permission_conflict
