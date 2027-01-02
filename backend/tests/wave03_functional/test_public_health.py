"""Wave 03 slice 6/8 — Public Health.

Synthetic surveillance, case, alert, cluster and report evidence through the
canonical PublicHealthService and AI-fabric detectors. Authorization is
evaluated by the canonical AuthorizationService at the slice boundary before
protected operations. Automation is denied declaration authority. No real
disease report, patient, national identifier, external notification or
government declaration is synthesized.

Residual: no canonical public-health workflow sets the declaration owner
fields. The exact blocker is asserted below and recorded in the evidence
document; an investigating/outbreak alert is not represented as a declaration.
"""

from __future__ import annotations

import pytest
from app.public_health.application.service import PublicHealthService
from app.public_health.domain.enums import AlertLevel, OutbreakStatus
from app.public_health.exceptions import DiseaseCaseNotFoundError
from app.public_health.infrastructure.models import OutbreakAlertModel

from tests.wave03_functional.support import (
    PH_ALERT_RAISE,
    PH_ALERT_UPDATE,
    PH_OUTBREAK_DECLARE,
    PH_REPORT_PUBLISH,
    PH_SURVEILLANCE_ANALYZE,
    CanonicalAuthorizationDenied,
    SharedEventBridge,
    assert_canonical_auth_audited,
    assert_no_events,
    foreign_principal_id,
    timestamp,
)

AUTOMATION_PRINCIPAL = "SYN-PRC-W03-PUBLIC-HEALTH-AUTOMATION"


async def test_public_health_synthetic_slice(
    canonical_authorization,
    in_memory_session,
    wave03_tenant,
    wave03_event_bus,
) -> None:
    guard = canonical_authorization
    bus, received = wave03_event_bus
    event_bridge = SharedEventBridge(bus, tenant_id=wave03_tenant, id_prefix="SYN-EVT-W03-PH")
    service = PublicHealthService(in_memory_session, event_bus=event_bridge)

    region = "SYN-REGION-W03-A"
    foreign_region = "SYN-REGION-W03-B"
    disease = "Synthetic reportable condition"
    disease_code = "SYN-DIS-0001"

    # Negative canonical-authorization checks happen before any service call.
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id="",
            permission=PH_SURVEILLANCE_ANALYZE,
            resource_id="SYN-CLUSTER-W03-UNAUTH",
        )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=PH_SURVEILLANCE_ANALYZE,
            resource_id="SYN-CLUSTER-W03-FOREIGN",
        )
    assert in_memory_session.objects == []

    # Canonical AI-fabric surveillance signal using synthetic case counts.
    await guard.authorize(permission=PH_SURVEILLANCE_ANALYZE, resource_id="SYN-SIGNAL-W03-000001")
    analysis = service.analyze_surveillance(
        disease=disease,
        region=region,
        case_count=12,
        expected_daily=2,
    )
    assert analysis["alert_level"] == "critical"
    assert analysis["expected_count"] == 2
    assert service.list_signals(alert_level="critical", region=region)
    assert service.list_signals(region=foreign_region) == []

    # Canonical PublicHealthService.detect_outbreak_cluster with five synthetic
    # cases. The resulting record is an investigating alert, not a declaration.
    await guard.authorize(permission=PH_SURVEILLANCE_ANALYZE, resource_id="SYN-CLUSTER-W03-000001")
    synthetic_cases = [{"date": "2026-11-29", "confirmed": index < 3} for index in range(5)]
    detection = service.detect_outbreak_cluster(disease, region, synthetic_cases)
    assert detection["alert_raised"] is True
    assert detection["confirmed_cases"] == 3
    detected = service.list_alerts(
        status=OutbreakStatus.INVESTIGATING.value,
        alert_level=AlertLevel.OUTBREAK.value,
        region=region,
    )
    assert len(detected) == 1
    outbreak_alert = detected[0]
    assert outbreak_alert.status == "investigating"
    assert outbreak_alert.declared_by == ""
    assert outbreak_alert.declared_over_at == ""

    # A lower-severity information alert also remains an alert. Status updates
    # may set declared_over_at, but they never create a declaration owner.
    await guard.authorize(permission=PH_ALERT_RAISE, resource_id="SYN-ALERT-W03-000001")
    information_alert = service.raise_alert(
        {
            "id": "SYN-ALERT-W03-000001",
            "lab_id": 7003,
            "disease": disease,
            "disease_code": disease_code,
            "region": region,
            "confirmed_cases": 1,
            "suspected_cases": 1,
            "alert_level": AlertLevel.INFORMATION.value,
            "status": OutbreakStatus.MONITORING.value,
            "first_detected": timestamp(),
            "is_deleted": False,
            "version": 1,
        }
    )
    assert information_alert.status == "monitoring"
    await guard.authorize(permission=PH_ALERT_UPDATE, resource_id=information_alert.id)
    updated = service.update_alert_status(
        information_alert.id,
        OutbreakStatus.INVESTIGATING.value,
        notes="synthetic review",
    )
    assert updated.status == "investigating"

    alert_models = [
        item for item in in_memory_session.objects if isinstance(item, OutbreakAlertModel)
    ]
    assert len(alert_models) == 2
    assert all(item.declared_by in (None, "") for item in alert_models)
    assert all(item.declared_over_at is None for item in alert_models)

    # Declaration authority is distinct from alert handling. The authorized
    # actor passes the canonical declaration permission check; automation does
    # not. No canonical service method writes declared_by, so the test does not
    # claim that a legal declaration occurred.
    await guard.authorize(permission=PH_OUTBREAK_DECLARE, resource_id=information_alert.id)
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=AUTOMATION_PRINCIPAL,
            permission=PH_OUTBREAK_DECLARE,
            resource_id=information_alert.id,
        )
    assert all(item.declared_by in (None, "") for item in alert_models)

    # A declared_over status is still not a declaration: the owner field stays
    # empty. This is the exact canonical blocker, asserted rather than worked
    # around by writing the field from the test.
    await guard.authorize(permission=PH_ALERT_UPDATE, resource_id=information_alert.id)
    declared_over = service.update_alert_status(
        information_alert.id,
        OutbreakStatus.DECLARED_OVER.value,
        notes="synthetic declared-over transition",
    )
    information_model = next(item for item in alert_models if item.id == information_alert.id)
    assert declared_over.status == "declared_over"
    assert information_model.declared_over_at is not None
    assert information_model.declared_by in (None, "")

    # Canonical disease case and report paths use the same in-memory boundary.
    await guard.authorize(permission=PH_ALERT_RAISE, resource_id="SYN-CASE-W03-000001")
    case = service.report_case(
        {
            "id": "SYN-CASE-W03-000001",
            "lab_id": 7003,
            "disease_code": disease_code,
            "disease_name": disease,
            "region": region,
            "district": "SYN-DISTRICT-0001",
            "patient_age": 30,
            "patient_gender": "X",
            "is_confirmed": False,
            "source": "synthetic-signal",
            "reported_by": "SYN-ACT-W03-PH-0001",
            "reported_at": timestamp(),
            "is_deleted": False,
            "version": 1,
        }
    )
    await guard.authorize(permission=PH_REPORT_PUBLISH, resource_id="SYN-REPORT-W03-000001")
    report = service.publish_report(
        {
            "id": "SYN-REPORT-W03-000001",
            "lab_id": 7003,
            "report_type": "weekly",
            "period_start": timestamp("2026-11-23T00:00:00+00:00"),
            "period_end": timestamp("2026-11-29T00:00:00+00:00"),
            "region": region,
            "total_cases": 1,
            "diseases_reported": [{"code": disease_code, "count": 1}],
            "published_by": "SYN-ACT-W03-PH-0001",
            "is_deleted": False,
            "version": 1,
        }
    )
    assert report.published_by == "SYN-ACT-W03-PH-0001"

    # Failure handling and tenant isolation through canonical query surfaces.
    with pytest.raises(DiseaseCaseNotFoundError):
        service.get_case("SYN-CASE-W03-MISSING")
    assert service.get_case(case.id) == case
    # The synthetic timestamp is fixed to 2026-11-29; keep the query window date-stable.\n    assert service.get_case_stats(region=region, days=60)["total_cases"] == 1
    assert [item.id for item in service.list_cases(disease_code=disease_code, region=region)] == [
        case.id
    ]
    assert [item.id for item in service.list_reports(report_type="weekly", region=region)] == [
        report.id
    ]
    assert service.list_cases(region=foreign_region) == []
    assert service.list_reports(region=foreign_region) == []
    assert service.list_alerts(region=foreign_region) == []

    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=PH_REPORT_PUBLISH,
            resource_id=report.id,
        )

    # PublicHealthService has no _emit call sites, so the canonical bridge and
    # kernel store must remain empty. No event is invented for this slice.
    assert_no_events(bus, received)
    assert_canonical_auth_audited(guard.audit, allow=True, deny=True)
    assert in_memory_session.commit_count == 7
