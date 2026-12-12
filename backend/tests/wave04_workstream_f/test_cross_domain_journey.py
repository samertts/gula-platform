"""One synthetic national journey across canonical domain surfaces.

Flow: citizen registration/MPI -> EHR read gate -> LIMS result/FHIR mapping ->
pharmacy stock -> public-health case -> notification boundary -> event/audit/
observability -> gateway failure path -> offline replay.

Every boundary is labelled: DB = IN_MEMORY_SIMULATION, broker = IN_MEMORY,
devices/mobile = SIMULATED. Domain verdicts, state transitions and mappings come
from canonical modules. The test proves business state changes, persistence
counters, tenant isolation, event delivery/dedup, audit chain, failure recovery
and offline conflict decisions in one journey.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app._compat import UTC
from app.citizen_platform.emergency import EmergencyAccessService
from app.citizen_platform.offline import CitizenOfflineService
from app.citizen_platform.privacy import ConsentEngine
from app.domain_platform.core import SHARED_CORE_SERVICES
from app.domain_platform.shared_core import SHARED_CORE_CATALOG
from app.ehr.clinical_read_gate import ClinicalEhrReadDenied, ClinicalEhrReadGate
from app.health_core.integration.offline import ApplyStatus
from app.identity.models.account import Account, AccountStatus
from app.identity.models.assignment import Assignment
from app.identity.models.identity import IdentityRecord
from app.identity.models.legacy_account_link import LegacyAccountLink
from app.identity.models.policy import IdentityPolicy
from app.integration.fhir_r4_exchange import SyntheticFHIRReadOnlyExchange
from app.lims.fhir_mappers import result_to_fhir, specimen_to_fhir
from app.lims.services import OrderService, ResultService, SpecimenService
from app.models.canonical_patient import CanonicalPatient, CitizenLink, PatientLink
from app.models.clinical_scope import ClinicalEhrFacilityBinding, ClinicalLabFacilityBinding
from app.models.organization import Facility, Organization
from app.models.tenant import Tenant
from app.national.repositories.citizen_repository import CitizenRepository
from app.national.services.citizen_service import CitizenService
from app.notifications import service as notification_module
from app.notifications.service import NotificationService
from app.pharmacy.inventory import StockAdjustmentService
from app.pharmacy.models import DrugBatch
from app.public_health.application.service import PublicHealthService
from app.services import metrics_service
from app.services.audit_service import verify_audit_chain
from app.services.mpi.canonical_service import find_or_create_canonical, link_citizen
from app.services.mpi.models import Citizen as MpiCitizen
from fastapi import HTTPException

from shared.observability.tracer import Tracer

from .adapters.canonical_db_adapter import LAB_FOREIGN
from .adapters.domain_event_capture import CITIZEN_CREATED
from .adapters.gateway_failure_probe import GatewayFailureProbe, SyntheticGatewayFault
from .adapters.offline_replay_probe import OfflineReplayProbe
from .support import (
    ACCOUNT_ID,
    CORRELATION_ID,
    FACILITY_ID,
    ORG_ID,
    TENANT_FOREIGN,
    TENANT_PRIMARY,
    health_event,
    new_event_harness,
    new_fixtures,
    synthetic_nid_hash,
)

NATIONAL_FACILITY = "SYN-W04F-FAC-0001"
ROLE_ID = "SYN-W04F-ROLE-0001"
PERSON_ID = "SYN-W04F-PERSON-0001"
PERMISSION = "clinical.ehr.record.read"
RESOURCE_TYPE = "clinical_ehr_record_read"


class SyntheticNotificationSender:
    """Injected at the canonical sender seam; no network or credentials."""

    def __init__(self, *, fail_first: int = 0) -> None:
        self.fail_first = fail_first
        self.calls: list[dict[str, Any]] = []

    def send_ntfy(self, body: str, *, title: str, topic: str, priority: str, tags: str) -> bool:
        self.calls.append({"topic": topic, "title": title, "priority": priority})
        return len(self.calls) > self.fail_first


def _install_ehr_rows(fx: Any) -> None:
    fx.add(
        "legacy_link",
        LegacyAccountLink(
            source_kind="lab_user",
            legacy_account_id=42,
            canonical_account_id=ACCOUNT_ID,
            source_fingerprint="SYN-W04F-FINGERPRINT",
            status="migrated",
            rollback_token="SYN-W04F-ROLLBACK",
        ),
    )
    fx.add(
        "account",
        Account(
            id=ACCOUNT_ID,
            identity_id="SYN-W04F-IDENTITY-0001",
            status=AccountStatus.active.value,
            is_active=True,
            is_locked=False,
        ),
    )
    fx.add(
        "identity",
        IdentityRecord(
            id="SYN-W04F-IDENTITY-0001",
            uuid="SYN-W04F-UUID-0001",
            person_id=PERSON_ID,
            identity_type="government_workforce",
            status="active",
            is_active=True,
            issued_at=datetime.now(UTC) - timedelta(days=1),
        ),
    )
    fx.add(
        "lab_binding",
        ClinicalLabFacilityBinding(
            legacy_lab_id=fx.session.lab_ids[0],
            facility_resource_id=501,
            status="active",
            mapping_version=2,
        ),
    )
    fx.add(
        "ehr_binding",
        ClinicalEhrFacilityBinding(
            national_facility_id=NATIONAL_FACILITY,
            facility_resource_id=501,
            status="active",
            mapping_version=3,
        ),
    )
    fx.add(
        "facility",
        Facility(
            id=501,
            facility_id=FACILITY_ID,
            name_en="Synthetic Facility",
            name_ar="",
            facility_type="lab",
            organization_id=601,
            is_active=True,
        ),
    )
    fx.add(
        "organization",
        Organization(
            id=601,
            org_id=ORG_ID,
            name_en="Synthetic Organization",
            name_ar="",
            org_type="health",
            tenant_id=701,
            is_active=True,
        ),
    )
    fx.add(
        "tenant",
        Tenant(
            id=701,
            tenant_id=TENANT_PRIMARY,
            name_en="Synthetic Tenant",
            name_ar="",
            tenant_type="governorate",
            is_active=True,
        ),
    )
    fx.add(
        "assignment",
        Assignment(
            id="SYN-W04F-ASSIGN-0001",
            uuid="SYN-W04F-ASSIGN-UUID",
            employment_id="SYN-W04F-EMPLOYMENT",
            person_id=PERSON_ID,
            role_id=ROLE_ID,
            assignment_type="employment",
            clinical_organization_resource_id=601,
            clinical_facility_resource_id=501,
            status="active",
            is_active=True,
            is_primary=True,
            start_date=date.today() - timedelta(days=30),
            is_temporary=False,
            is_emergency=False,
        ),
    )
    fx.add(
        "policy",
        IdentityPolicy(
            policy_id="SYN-W04F-EHR-POLICY",
            effect="allow",
            actions=[PERMISSION],
            resources=["clinical.ehr.record"],
            subjects={"role_ids": [ROLE_ID]},
            conditions={
                "clinical_organization_resource_ids": ["601"],
                "clinical_facility_resource_ids": [501],
            },
            priority=10,
            version="1.0",
            is_active=True,
            is_enabled=True,
        ),
    )


async def _register_and_link_citizen(fx: Any, harness: Any, mpi_citizen: MpiCitizen) -> Any:
    service = CitizenService(CitizenRepository(fx.session), db=fx.session)
    created = await service.register_citizen(
        {
            "national_id_hash": synthetic_nid_hash("journey-citizen"),
            "first_name": "Synthetic",
            "last_name": "Journey",
            "date_of_birth": date(2000, 1, 1),
            "gender": "F",
            "correlation_id": CORRELATION_ID,
        }
    )
    emission = harness.capture.by_name(CITIZEN_CREATED)
    assert len(emission) == 1
    harness.kernel.bridge(emission[0], tenant_id=fx.session.tenant_id)
    harness.kernel.assert_delivered(name=CITIZEN_CREATED, tenant_id=fx.session.tenant_id)
    canonical = find_or_create_canonical(fx.session, mpi_citizen)
    link_citizen(fx.session, mpi_citizen.id, canonical.id, method="journey", confidence=1.0)
    return created


def _lims_flow(fx: Any) -> tuple[Any, Any, Any, Any]:
    order = OrderService.create_lims_order(
        fx.session,
        order_id=7001,
        lab_id=fx.session.lab_ids[0],
        user_id=42,
        accession_number="SYN-W04F-ACC-0001",
    )
    specimen = SpecimenService.register(
        fx.session,
        order_id=order.order_id,
        lab_id=fx.session.lab_ids[0],
        specimen_type="blood",
        barcode="SYN-W04F-BARCODE-0001",
        user_id=42,
    )
    for target in (
        "registered",
        "collected",
        "received",
        "accepted",
        "analyzing",
        "analyzed",
        "verified",
        "validated",
    ):
        specimen = SpecimenService.transition(fx.session, specimen, target, user_id=42)
    result = ResultService.create_result(
        fx.session,
        specimen_id=specimen.id,
        order_id=order.order_id,
        lab_id=fx.session.lab_ids[0],
        test_code="GLU",
        test_name="Synthetic glucose",
        user_id=42,
        value_numeric=92.0,
        unit="mg/dL",
    )
    return order, specimen, result, order


@pytest.mark.asyncio
async def test_cross_domain_journey_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    snapshot_before = fx.session.snapshot()
    route = "/synthetic/journey/report"

    try:
        # 1-2. Citizen registration emits a real event; MPI links a canonical identity.
        mpi_citizen = MpiCitizen(
            id=88001,
            citizen_ulid="SYNULIDJOURNEY0001",
            nid_hash=synthetic_nid_hash("mpi-journey"),
            name_canonical="Synthetic Journey",
            name_blocking_key="SYNJOURNEY",
            birth_year=2000,
            birth_month=1,
            birth_day=1,
            gender="F",
            status="active",
        )
        fx.add("mpi_citizen", mpi_citizen)
        citizen = await _register_and_link_citizen(fx, harness, mpi_citizen)
        assert fx.session.query(CanonicalPatient).count() == 1
        assert fx.session.query(CitizenLink).count() == 1
        assert fx.session.query(PatientLink).count() == 0

        # 3. EHR gate: allow with exact scope, deny with a mismatched facility.
        _install_ehr_rows(fx)
        lab_user = SimpleNamespace(id=42, lab_id=fx.session.lab_ids[0], role="lab_tech")
        gate = ClinicalEhrReadGate()
        context = gate.authorize(
            db=fx.session, lab_user=lab_user, national_facility_id=NATIONAL_FACILITY
        )
        assert context.tenant_id == 701
        assert context.person_id == PERSON_ID
        assert context.lab_mapping_version == 2 and context.ehr_mapping_version == 3
        binding = fx.records["ehr_binding"]
        binding.facility_resource_id = 999
        with pytest.raises(ClinicalEhrReadDenied) as denied:
            gate.authorize(db=fx.session, lab_user=lab_user, national_facility_id=NATIONAL_FACILITY)
        assert denied.value.reason == "facility_scope_mismatch"
        binding.facility_resource_id = 501

        # 4-5. LIMS state machine + FHIR mapping; invalid transition fails closed.
        order, specimen, result, _ = _lims_flow(fx)
        assert specimen.status == "validated"
        assert result.validation_status in {"auto_validated", "validated", "flagged"}
        with pytest.raises(HTTPException) as transition_denied:
            SpecimenService.transition(fx.session, specimen, "ordered", user_id=42)
        assert transition_denied.value.status_code == 409
        fhir_specimen = specimen_to_fhir(specimen)
        fhir_observation = result_to_fhir(result)
        assert fhir_specimen["resourceType"] == "Specimen"
        assert fhir_observation["resourceType"] == "Observation"
        assert fhir_observation["valueQuantity"]["value"] == 92.0
        exchange = SyntheticFHIRReadOnlyExchange(enabled=True)
        bundle = exchange.read_bundle()
        assert bundle["id"] == "synthetic-bundle-001"
        assert exchange.audit.decisions[0].outcome == "allowed"

        # 6. Pharmacy inventory changes business stock, not just logs.
        fx.add(
            "batch",
            DrugBatch(
                id="SYN-W04F-BATCH-0001",
                drug_catalog_id="SYN-W04F-DRUG-0001",
                batch_number="SYN-W04F-BN-0001",
                expiry_date=date.today() + timedelta(days=180),
                quantity_initial=100,
                quantity_remaining=100,
            ),
        )
        pharmacy = StockAdjustmentService(fx.session, user_id=42, lab_id=fx.session.lab_ids[0])
        stock = pharmacy.add_stock(
            "SYN-W04F-DRUG-0001", "SYN-W04F-BATCH-0001", 20, warehouse_id="SYN-W04F-WH"
        )
        assert stock.quantity == 20
        assert (
            pharmacy.remove_stock(
                "SYN-W04F-DRUG-0001", "SYN-W04F-BATCH-0001", 5, warehouse_id="SYN-W04F-WH"
            ).quantity
            == 15
        )
        assert fx.session.query(type(stock)).first().available_quantity == 15

        # 7. Public Health state change is real; no event emission is claimed.
        ph = PublicHealthService(fx.session, event_bus=None)
        case = ph.report_case(
            {
                "tenant_id": fx.session.tenant_id,
                "disease_code": "SYN-DIS-0001",
                "region": "SYN-REGION-0001",
                "reported_at": datetime.now(UTC),
                "is_confirmed": True,
            }
        )
        assert case.id
        assert len(ph.list_cases(disease_code="SYN-DIS-0001")) == 1

        # 8. Notification boundary: canonical service, synthetic sender seam.
        sender = SyntheticNotificationSender(fail_first=1)
        monkeypatch.setattr(notification_module, "get_sender", lambda: sender)
        notifications = NotificationService()
        failed = notifications.send_ntfy(
            "SYN-W04F-TOPIC", title="Journey", body="Synthetic notification"
        )
        succeeded = notifications.send_ntfy(
            "SYN-W04F-TOPIC", title="Journey", body="Synthetic notification"
        )
        assert failed.success is False and succeeded.success is True
        assert len(sender.calls) == 2

        # 9. Tenant boundary: a foreign tenant cannot see primary-tenant rows.
        foreign = new_fixtures(tenant_id=TENANT_FOREIGN, lab_id=LAB_FOREIGN)
        assert foreign.session.query(CanonicalPatient).count() == 0
        assert foreign.session.query(type(order)).count() == 0

        # 10. Observability: canonical metrics/tracer with synthetic labels.
        metrics_service.record_request("GET", route, 403, 0.01)
        metrics_service.record_security_event("permission_denied", "GET", route)
        exposition = metrics_service.security_metrics_exposition()
        assert route in exposition
        tracer = Tracer("SYN-W04F-SERVICE")
        span = tracer.start_span("journey", trace_id="SYN-W04F-TRACE")
        headers = tracer.inject_headers(span)
        assert tracer.extract_from_headers(headers).trace_id == "SYN-W04F-TRACE"

        # 11. Gateway failure: canonical short-circuit and retry-safe recovery.
        gateway = GatewayFailureProbe()
        gateway.register_route(
            "/synthetic/journey/send",
            lambda _: "SYN-W04F-OK",
            validator=lambda request: request.get("tenant_id") == TENANT_PRIMARY,
        )
        with pytest.raises(SyntheticGatewayFault, match="validation"):
            gateway.guarded_call("/synthetic/journey/send", {"tenant_id": TENANT_FOREIGN})
        assert (
            gateway.guarded_call("/synthetic/journey/send", {"tenant_id": TENANT_PRIMARY})
            == "SYN-W04F-OK"
        )

        # 12. Audit chain: canonical log_action entries from EHR/LIMS/pharmacy.
        verification = verify_audit_chain(fx.session)
        logs = [item for item in fx.session.store.objects if type(item).__name__ == "AuditLog"]
        audit_actions = [item.action for item in logs]
        assert verification["status"] == "intact"
        assert verification["verified"] is True
        assert verification["entries_checked"] >= 5
        assert verification["last_verified_hash"]
        assert "clinical.ehr.record.read.allowed" in audit_actions
        assert "clinical.ehr.record.read.denied" in audit_actions
        assert "create" in audit_actions and "transition" in audit_actions
        assert "inventory.add_stock" in audit_actions and "inventory.remove_stock" in audit_actions

        # 13-14. Citizen mobile boundary: offline queue, consent and emergency grant.
        offline = CitizenOfflineService()
        action = offline.queue_action(str(citizen.id), "view_result", {"entity_id": str(result.id)})
        manifest = offline.sync_pending_actions(str(citizen.id))
        assert manifest.total_changes == 1 and manifest.pending_actions == 0
        assert offline.get_sync_status(str(citizen.id))["synced_actions"] == 1
        consent = ConsentEngine()
        grant = consent.grant_consent(str(citizen.id), "lab_result", "SYN-W04F-LAB")
        assert consent.check_consent(str(citizen.id), "lab_result", "SYN-W04F-LAB") is True
        consent.revoke_consent(str(citizen.id), grant.id, "journey complete")
        assert consent.check_consent(str(citizen.id), "lab_result", "SYN-W04F-LAB") is False
        emergency = EmergencyAccessService()
        emergency_grant = emergency.grant_emergency_access(
            str(citizen.id), "SYN-W04F-RESponder", "SYN-W04F-ACTOR", "Synthetic emergency"
        )
        assert emergency.is_access_valid(str(citizen.id), "SYN-W04F-RESponder") is True
        emergency.revoke_emergency_access(emergency_grant.id, "SYN-W04F-ACTOR")
        assert emergency.is_access_valid(str(citizen.id), "SYN-W04F-RESponder") is False
        assert action.synced is True

        # 15. Offline replay: no silent last-write-wins.
        replay = OfflineReplayProbe(fx.session.tenant_id)
        first = health_event("journey.result.created", version=1)
        second = health_event("journey.result.validated", version=2)
        stale = health_event("journey.result.stale", version=1)
        assert replay.apply(first).status is ApplyStatus.APPLIED
        assert replay.apply(second).status is ApplyStatus.APPLIED
        assert replay.apply(stale).status is ApplyStatus.CONFLICT
        replay.assert_tenant_isolation()
        replay.assert_version(first, 2)

        # Explicit commit semantics for the whole simulated persistence boundary.
        after = fx.session.snapshot()
        assert len(after) > len(snapshot_before)
        fx.session.commit()
        assert fx.session.commit_count >= 1
        assert fx.session.commit_snapshots[-1] == after
    finally:
        harness.close()


def test_shared_core_catalog_proves_no_duplicate_system_was_created() -> None:
    root = Path(__file__).resolve().parents[3]
    expected = {
        "authorization": "backend/app/identity/services/authorization_service.py",
        "audit": "backend/app/identity/models/audit.py",
        "event_bus": "shared/events",
        "notifications": "backend/app/notifications",
    }
    for service, provider in expected.items():
        assert SHARED_CORE_CATALOG[service]["provider"] == provider
        assert (root / provider).exists()
    assert set(SHARED_CORE_CATALOG) <= set(SHARED_CORE_SERVICES)
    assert not (root / "backend/tests/wave04_workstream_f/authorization_engine.py").exists()
