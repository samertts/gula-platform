"""Shared fixtures for the Wave 03 synthetic functional slices.

Every fixture is in-memory and synthetic. No production route, database,
network, MPI client, government credential or real patient data is involved.
"""

from __future__ import annotations

import pytest
from app.health_core.authorization.engine import AuthorizationEngine
from app.health_core.authorization.guard import AuthorizedHealthCore, build_authorized_context
from app.health_core.authorization.models import Principal
from app.health_core.contracts.authorization import Role
from app.health_core.identity.synthetic import SyntheticPatientRegistry

from tests.wave03_functional.support import (
    InMemorySession,
    build_canonical_authorization_guard,
    facility_id,
    new_event_bus,
    organization_id,
    patient_ref,
    principal_id,
    tenant,
)


@pytest.fixture
def wave03_tenant() -> str:
    return tenant()


@pytest.fixture
def wave03_patient_ref() -> str:
    return patient_ref()


@pytest.fixture
def authorization_engine() -> AuthorizationEngine:
    return AuthorizationEngine()


@pytest.fixture
def authorized_context() -> AuthorizedHealthCore:
    guard = build_authorized_context(SyntheticPatientRegistry())
    owner = Principal(
        principal_id=principal_id(),
        tenant_id=tenant(),
        roles=frozenset({Role.VIEWER, Role.CLINICIAN, Role.LAB_TECHNICIAN}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    )
    guard.register_practitioner(
        owner,
        tenant_id=tenant(),
        idempotency_key=principal_id(),
        role="physician",
        qualification="synthetic qualification",
    )
    guard.register_organization(
        owner,
        tenant_id=tenant(),
        idempotency_key=organization_id(),
        label="Synthetic Wave 03 Organization",
    )
    guard.register_facility(
        owner,
        tenant_id=tenant(),
        idempotency_key=facility_id(),
        organization_id=organization_id(),
        label="Synthetic Wave 03 Facility",
        facility_type="hospital",
    )
    return guard


@pytest.fixture
def wave03_event_bus():
    return new_event_bus()


@pytest.fixture
def canonical_authorization():
    return build_canonical_authorization_guard()


@pytest.fixture
def in_memory_session() -> InMemorySession:
    return InMemorySession()
