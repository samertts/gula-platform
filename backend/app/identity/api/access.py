"""Authorization dependencies for NIAM control-plane routes.

Contract anchors (repository-documented, not invented here):

* ``docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md`` records that the
  lifecycle control-plane routes are mounted behind
  ``require_niam_control_plane_authority`` and that the authorized active NIAM
  roles are: ``master_admin``, ``ministry_admin``,
  ``organization_administrator``, ``security_administrator`` and
  ``compliance_officer``.
* ``backend/app/identity/api/workspaces.py`` provides the canonical
  authenticated NIAM actor. The sync actor dependency is the one the
  sync-database application can actually execute.
* ``backend/app/identity/services/authorization_service_v2.py`` is the
  canonical RBAC engine. Authority is derived from an *active* role assignment
  to an *active* role, scoped by a *valid* organizational membership.
* ``backend/app/clinical_gateway/session_facade.py`` is the canonical boundary
  for running the async-shaped NIAM services against the application's
  synchronous SQLAlchemy engine.

This module is fail-closed. Authority is never inferred from account type,
identity verification, session possession, request body/query/header values, or
a role name that is not attached to a live membership. Every privileged
decision is submitted to the canonical identity audit chain and committed
before it is enforced; if an allow decision cannot be audited, the request is
denied. (``get_db`` rolls back on exception, so a flushed-only deny entry would
otherwise be lost when the 403 propagates.)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from fastapi import Depends, HTTPException, status
from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app._compat import UTC
from app.clinical_gateway.session_facade import SyncSessionAsyncFacade
from app.database import get_db
from app.identity.api.workspaces import NiamActor, get_current_niam_actor_sync
from app.identity.models.audit import AuditAction
from app.identity.models.authorization import (
    CatalogStatus,
    Role,
    RoleAssignment,
    RoleAssignmentStatus,
)
from app.identity.models.membership import Membership, MembershipStatus
from app.identity.services.audit_service import AuditService

# National control-plane authority roles (AUD-SEC-001 / security register).
# The catalog seeds organization_administrator, security_administrator and
# compliance_officer; master_admin/ministry_admin remain part of the documented
# platform-authority contract even when provisioned outside the NIAM catalog.
_CONTROL_PLANE_AUTHORITIES = frozenset(
    {
        "master_admin",
        "ministry_admin",
        "organization_administrator",
        "security_administrator",
        "compliance_officer",
    }
)

# Control-plane authority is organizational management authority. A
# facility/department/unit/workspace-scoped assignment is not sufficient for a
# national control-plane operation and is denied by default.
_CONTROL_PLANE_SCOPE_TYPE = "organization"


def _control_plane_authority_statement(account_id: str, now: datetime) -> Select[Any]:
    """Build the canonical control-plane authority lookup.

    The lookup binds, in one statement:

    * the authenticated account (``RoleAssignment.account_id``);
    * a live assignment (status active, not expired);
    * an active role in the documented authority set, itself organization
      scoped;
    * a membership owned by the same account that is active, not expired, not
      revoked/suspended, and ``is_active`` (revocation resistance);
    * exact organizational/scope agreement between the assignment and its
      membership, including facility/department/unit/workspace binding (no
      cross-tenant or cross-scope privilege substitution);
    * organization-level scope only (control-plane authority is org-wide).
    """
    return (
        select(
            RoleAssignment.id.label("assignment_id"),
            RoleAssignment.organization_id.label("organization_id"),
            RoleAssignment.membership_id.label("membership_id"),
            RoleAssignment.scope_type.label("scope_type"),
            Role.role_key.label("role_key"),
        )
        .join(Role, Role.id == RoleAssignment.role_id)
        .join(Membership, Membership.id == RoleAssignment.membership_id)
        .where(
            RoleAssignment.account_id == account_id,
            RoleAssignment.status == RoleAssignmentStatus.active.value,
            or_(RoleAssignment.expires_at.is_(None), RoleAssignment.expires_at > now),
            RoleAssignment.scope_type == _CONTROL_PLANE_SCOPE_TYPE,
            Role.status == CatalogStatus.active.value,
            Role.scope_type == _CONTROL_PLANE_SCOPE_TYPE,
            Role.role_key.in_(_CONTROL_PLANE_AUTHORITIES),
            Membership.account_id == account_id,
            Membership.organization_id == RoleAssignment.organization_id,
            Membership.scope_type == RoleAssignment.scope_type,
            # Match the canonical ``_scope_matches_membership`` contract: the
            # assignment may not borrow a different facility/department/unit/
            # workspace binding than the membership it points at.
            Membership.facility_id.is_not_distinct_from(RoleAssignment.facility_id),
            Membership.department_id.is_not_distinct_from(RoleAssignment.department_id),
            Membership.unit_id.is_not_distinct_from(RoleAssignment.unit_id),
            Membership.workspace_id.is_not_distinct_from(RoleAssignment.workspace_id),
            Membership.status == MembershipStatus.active.value,
            Membership.is_active.is_(True),
            Membership.revoked_at.is_(None),
            Membership.suspended_at.is_(None),
            or_(Membership.expires_at.is_(None), Membership.expires_at > now),
        )
        .limit(1)
    )


def _deny() -> HTTPException:
    # Deliberately generic: do not disclose which binding failed.
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="NIAM control-plane authorization denied",
    )


async def _record_decision(
    session: SyncSessionAsyncFacade,
    actor: NiamActor,
    *,
    allowed: bool,
    assignment_id: str | None,
    organization_id: str | None,
    membership_id: str | None,
    role_key: str | None,
    scope_type: str | None,
) -> None:
    # AuditService is async-shaped but only uses add/flush, so the canonical
    # sync/async facade is the correct adapter (same as other NIAM callers).
    await AuditService(cast("AsyncSession", session)).record_event(
        action=(
            AuditAction.authz_allow_sensitive.value
            if allowed
            else AuditAction.authz_deny.value
        ),
        actor_id=actor.account.id,
        target_type="niam_control_plane",
        target_id=organization_id,
        organization_id=organization_id,
        metadata={
            "authority": "niam_control_plane",
            "assignment_id": assignment_id,
            "membership_id": membership_id,
            "role_key": role_key,
            "scope_type": scope_type,
            "session_id": actor.session.uuid,
            "decision": "allow" if allowed else "deny",
        },
        outcome="success" if allowed else "denied",
    )


async def require_niam_control_plane_authority(
    actor: NiamActor = Depends(get_current_niam_actor_sync),
    db: Session = Depends(get_db),
) -> NiamActor:
    """Authorize observation/mutation of national NIAM control planes.

    Authorization is resolved from the canonical NIAM RBAC catalog: the
    account must hold an ACTIVE assignment to an ACTIVE, organization-scoped
    authority role, backed by an ACTIVE, unexpired, unrevoked organizational
    membership whose scope exactly matches the assignment. Deny by default.

    The allow/deny decision is written and committed before it is enforced. If
    the decision cannot be audited or committed, the request is denied.
    """
    session = SyncSessionAsyncFacade(db)
    result = await session.execute(
        _control_plane_authority_statement(actor.account.id, datetime.now(UTC))
    )
    row = result.first()
    allowed = row is not None

    assignment_id = row.assignment_id if row is not None else None
    organization_id = row.organization_id if row is not None else None
    membership_id = row.membership_id if row is not None else None
    role_key = row.role_key if row is not None else None
    scope_type = row.scope_type if row is not None else None

    try:
        await _record_decision(
            session,
            actor,
            allowed=allowed,
            assignment_id=assignment_id,
            organization_id=organization_id,
            membership_id=membership_id,
            role_key=role_key,
            scope_type=scope_type,
        )
        # Durable evidence: get_db() rolls back on exception, so an uncommitted
        # deny entry would be lost when _deny() propagates. Commit before the
        # decision is enforced (fail closed if the commit fails).
        await session.commit()
    except Exception:
        # Audit integrity is mandatory for privileged decisions.
        raise _deny() from None

    if not allowed:
        raise _deny()

    return actor
