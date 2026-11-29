"""Wave 03 slice 8/8 — Citizen/mobile.

Synthetic consent, privacy dashboard, access audit, break-glass, offline queue
and sync evidence using the canonical citizen-platform modules. Authorization
is evaluated by the canonical AuthorizationService before each protected
operation. The canonical citizen-platform surfaces emit no kernel-bus events,
so this slice asserts that absence instead of manufacturing one. No mobile
device, push service, network, real citizen, national identifier or government
data is involved.
"""

from __future__ import annotations

import pytest
from app.citizen_platform.offline import CitizenOfflineService, OfflineSyncEngine
from app.citizen_platform.privacy import (
    AccessLogs,
    ConsentEngine,
    DataSharingControls,
    EmergencyBreakGlass,
    PrivacyDashboard,
)
from app.platform.sync import SyncChange

from tests.wave03_functional.support import (
    CITIZEN_CONSENT_MANAGE,
    CITIZEN_OFFLINE_SYNC,
    PATIENT_READ,
    CanonicalAuthorizationDenied,
    FailingSyncService,
    assert_canonical_auth_audited,
    assert_no_events,
    foreign_principal_id,
)

CITIZEN = "SYN-CIT-W03-MOB-0001"
FOREIGN_CITIZEN = "SYN-CIT-W03-MOB-9999"
GRANTEE = "SYN-ORG-W03-MOB-0001"


async def test_citizen_mobile_synthetic_slice(
    canonical_authorization,
    wave03_tenant,
    wave03_event_bus,
) -> None:
    guard = canonical_authorization
    bus, received = wave03_event_bus
    consents = ConsentEngine()
    access_logs = AccessLogs()
    dashboard = PrivacyDashboard(consents)
    sharing = DataSharingControls(consents)
    break_glass = EmergencyBreakGlass(access_logs)

    # Unauthenticated and foreign-tenant actors are denied by the canonical
    # service before any citizen-platform call is made.
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id="",
            permission=CITIZEN_CONSENT_MANAGE,
            resource_id=CITIZEN,
        )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=CITIZEN_CONSENT_MANAGE,
            resource_id=CITIZEN,
        )
    assert consents.get_consent_history(CITIZEN) == []
    assert access_logs.get_access_logs(CITIZEN) == []

    await guard.authorize(permission=CITIZEN_CONSENT_MANAGE, resource_id=CITIZEN)
    consent = consents.grant_consent(
        citizen_id=CITIZEN,
        scope="medical_record.read",
        granted_to=GRANTEE,
        granted_to_name="Synthetic Wave 03 organization",
        purpose="synthetic mobile app evidence",
        expires_in_days=1,
    )
    assert consents.check_consent(CITIZEN, "medical_record.read", GRANTEE) is True

    # Negative test: revocation immediately removes access, and another
    # citizen's consent cannot be used for this citizen.
    await guard.authorize(permission=CITIZEN_CONSENT_MANAGE, resource_id=CITIZEN)
    assert consents.revoke_consent(CITIZEN, consent.id, "synthetic revocation") is True
    assert consents.check_consent(CITIZEN, "medical_record.read", GRANTEE) is False
    assert consents.check_consent(FOREIGN_CITIZEN, "medical_record.read", GRANTEE) is False
    assert consents.get_active_consents(FOREIGN_CITIZEN) == []

    await guard.authorize(permission=CITIZEN_CONSENT_MANAGE, resource_id=CITIZEN)
    rule = sharing.add_sharing_rule(
        citizen_id=CITIZEN,
        partner="SYN-PARTNER-W03-0001",
        data_categories=["synthetic_observation"],
        purpose="synthetic sharing evidence",
        expires_in_days=1,
    )
    assert rule["status"] == "active"
    assert sharing.get_shared_partners(CITIZEN) == ["SYN-PARTNER-W03-0001"]
    await guard.authorize(permission=CITIZEN_CONSENT_MANAGE, resource_id=CITIZEN)
    assert consents.revoke_consent(CITIZEN, rule["id"], "synthetic rule removal") is True
    assert consents.check_consent(CITIZEN, "data_sharing", "SYN-PARTNER-W03-0001") is False

    # Access audit and privacy dashboard use only synthetic access events.
    await guard.authorize(permission=PATIENT_READ, resource_id="SYN-REC-W03-0001")
    record_read = access_logs.log_access(
        citizen_id=CITIZEN,
        accessed_by="SYN-ACT-W03-MOB-0001",
        action="medical_record.read",
        resource_type="MedicalRecord",
        resource_id="SYN-REC-W03-0001",
        purpose="synthetic mobile view",
    )
    await guard.authorize(permission=PATIENT_READ, resource_id="SYN-REC-W03-9999")
    access_logs.log_access(
        citizen_id=FOREIGN_CITIZEN,
        accessed_by="SYN-ACT-W03-MOB-9999",
        action="medical_record.read",
        resource_type="MedicalRecord",
        resource_id="SYN-REC-W03-9999",
        purpose="synthetic foreign-citizen view",
    )
    await guard.authorize(permission=PATIENT_READ, resource_id="SYN-REC-W03-0001")
    event = break_glass.activate(
        citizen_id=CITIZEN,
        accessed_by="SYN-ACT-W03-MOB-0002",
        reason="synthetic break-glass drill",
        resources_accessed=["SYN-REC-W03-0001"],
    )
    assert break_glass.deactivate(event["id"]) is True
    assert break_glass.get_active_events(CITIZEN) == []
    assert len(access_logs.get_emergency_access_logs(CITIZEN)) == 1
    assert access_logs.get_emergency_access_logs(FOREIGN_CITIZEN) == []

    # Persistence assertions across the canonical citizen-platform objects.
    summary = dashboard.get_privacy_summary(CITIZEN)
    assert summary["total_consents"] == 2
    assert summary["revoked_consents"] == 2
    assert summary["active_consents"] == 0
    citizen_logs = access_logs.get_access_logs(CITIZEN)
    assert {item.id for item in citizen_logs} == {
        record_read.id,
        access_logs.get_emergency_access_logs(CITIZEN)[0].id,
    }
    assert {item.action for item in citizen_logs} == {
        "medical_record.read",
        "break_glass_activated",
    }
    assert access_logs.get_access_logs(FOREIGN_CITIZEN)[0].citizen_id == FOREIGN_CITIZEN
    assert consents.get_consent_history(CITIZEN)[0].purpose == "synthetic mobile app evidence"

    # Failure handling: one synthetic offline action syncs, one is rejected by
    # the injected boundary failure and remains pending with an error.
    await guard.authorize(permission=CITIZEN_OFFLINE_SYNC, resource_id=CITIZEN)
    sync_service = FailingSyncService(fail_on_entity="SYN-ACTION-FAIL")
    offline = CitizenOfflineService(sync_service)
    synced_action = offline.queue_action(
        CITIZEN,
        "observation.update",
        {"entity_id": "SYN-OBS-W03-0001", "value": "synthetic"},
    )
    failed_action = offline.queue_action(
        CITIZEN,
        "observation.update",
        {"entity_id": "SYN-ACTION-FAIL", "value": "synthetic"},
    )
    await guard.authorize(permission=CITIZEN_OFFLINE_SYNC, resource_id=CITIZEN)
    manifest = offline.sync_pending_actions(CITIZEN)
    assert manifest.total_changes == 1
    assert manifest.failed_actions == 1
    assert [item.id for item in offline.get_sync_history(CITIZEN)] == [synced_action.id]
    assert [item.id for item in offline.get_pending_actions(CITIZEN)] == [failed_action.id]
    assert "synthetic sync rejection" in failed_action.sync_error

    await guard.authorize(permission=CITIZEN_OFFLINE_SYNC, resource_id=CITIZEN)
    sync_engine = OfflineSyncEngine(sync_service)
    sync_engine.cache_data(CITIZEN, "medical_record", {"item_count": 1})
    assert sync_engine.get_cached_data(CITIZEN, "medical_record") == {"item_count": 1}
    assert len(sync_engine.pull_remote_changes(CITIZEN)) == 1
    local_change = SyncChange(id="SYN-CHANGE-W03-LOCAL", entity_id="SYN-OBS-W03-0001", version=2)
    remote_change = SyncChange(id="SYN-CHANGE-W03-REMOTE", entity_id="SYN-OBS-W03-0001", version=1)
    assert sync_engine.resolve_conflict(local_change, remote_change).id == local_change.id
    assert sync_engine.invalidate_cache(CITIZEN, "medical_record") is True

    # Tenant isolation: another citizen has no offline state and no cache.
    assert offline.get_sync_status(FOREIGN_CITIZEN) == {
        "citizen_id": FOREIGN_CITIZEN,
        "pending_actions": 0,
        "synced_actions": 0,
        "total_actions": 0,
    }
    assert sync_engine.get_cached_data(FOREIGN_CITIZEN, "medical_record") is None
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=CITIZEN_OFFLINE_SYNC,
            resource_id=FOREIGN_CITIZEN,
        )

    # Citizen-platform consent/offline modules emit no kernel-bus events.
    assert_no_events(bus, received)
    assert_canonical_auth_audited(guard.audit, allow=True, deny=True)
    assert wave03_tenant == "SYN-WAVE03-0001"
