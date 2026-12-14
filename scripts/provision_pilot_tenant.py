#!/usr/bin/env python3
"""Provision a pilot laboratory tenant through an explicit, audited path.

This creates the *laboratory-scoped* operational tenant used by the LIMS UI:

  * one lab (tenant) row,
  * one active subscription that grants the clinical capabilities the pilot
    needs,
  * a lab administrator, an optional reviewer (doctor), and an optional
    technician, each with an explicit lab-scoped RBAC role.

It deliberately does **not** create NIAM control-plane authority. NIAM
privileges are organization-scoped and must be granted separately through the
audited NIAM access APIs; a lab account created here cannot manage the NIAM
control plane.

The script is idempotent: repeated runs reuse the lab/subscription and reset
the password of accounts it owns. It never prints secrets.

Usage:
    DATABASE_URL=postgresql://... python scripts/provision_pilot_tenant.py \
        --lab-name "GULA Pilot Lab" \
        --admin-email pilot-admin@example.org --admin-password '...' \
        --reviewer-email pilot-reviewer@example.org --reviewer-password '...' \
        --technician-email pilot-tech@example.org --technician-password '...'
"""

from __future__ import annotations

import argparse
import os
import sys

# Make ``app`` importable when the script is run from the repository root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "backend"))
sys.path.insert(0, _REPO_ROOT)

# Import every model package so SQLAlchemy can resolve string-based
# relationships (for example CitizenLink -> Citizen) before any query runs.
import app.identity.models  # noqa: E402
import app.models  # noqa: E402
import app.services.mpi.models  # noqa: E402,F401
from sqlalchemy.orm import Session, configure_mappers  # noqa: E402

configure_mappers()

from app.database import SessionLocal  # noqa: E402
from app.models.lab import Lab  # noqa: E402
from app.models.lab_user import LabUser  # noqa: E402
from app.models.subscription import LabSubscription  # noqa: E402
from app.security.auth import hash_password  # noqa: E402
from app.services.audit_service import log_action  # noqa: E402

from shared.rbac import EXTENDED_VALID_ROLES  # noqa: E402

MIN_PASSWORD_LENGTH = 12


def _require_password(label: str, value: str | None) -> str:
    if not value:
        raise SystemExit(f"{label} password is required")
    if len(value) < MIN_PASSWORD_LENGTH:
        raise SystemExit(f"{label} password must be at least {MIN_PASSWORD_LENGTH} characters")
    return value


def _upsert_lab(db: Session, name: str, city: str) -> Lab:
    lab = db.query(Lab).filter(Lab.name == name).first()
    if lab is None:
        lab = Lab(name=name, city=city, is_active=True)
        db.add(lab)
        db.flush()
        print(f"created lab id={lab.id} name={lab.name!r}")  # noqa: T201
    else:
        print(f"reusing lab id={lab.id} name={lab.name!r}")  # noqa: T201
    return lab


def _ensure_subscription(db: Session, lab: Lab, tier: str) -> LabSubscription:
    sub = db.query(LabSubscription).filter(LabSubscription.lab_id == lab.id).first()
    if sub is None:
        sub = LabSubscription(
            lab_id=lab.id,
            tier=tier,
            deployment_mode="single",
            security_level="standard",
            is_active=True,
        )
        db.add(sub)
        db.flush()
        print(f"created subscription id={sub.id} tier={tier}")  # noqa: T201
    else:
        changed = False
        if sub.tier != tier:
            sub.tier = tier
            changed = True
        if not sub.is_active:
            sub.is_active = True
            changed = True
        suffix = " (updated)" if changed else ""
        print(f"reusing subscription id={sub.id} tier={sub.tier}{suffix}")  # noqa: T201
    return sub


def _upsert_user(
    db: Session,
    *,
    lab: Lab,
    role: str,
    email: str,
    name: str,
    password: str,
    created_by: int | None,
) -> LabUser:
    if role not in EXTENDED_VALID_ROLES:
        raise SystemExit(f"role {role!r} is not a valid RBAC role")
    email = email.strip().lower()
    user = db.query(LabUser).filter(LabUser.email == email).first()
    password_hash = hash_password(password)
    if user is None:
        user = LabUser(
            lab_id=lab.id,
            name=name,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_by=created_by,
        )
        db.add(user)
        db.flush()
        print(f"created {role} id={user.id} email={email}")  # noqa: T201
    else:
        if user.lab_id != lab.id:
            raise SystemExit(f"email {email} already belongs to another lab; refusing to move it")
        user.name = name
        user.password_hash = password_hash
        user.role = role
        user.is_active = True
        print(f"updated {role} id={user.id} email={email}")  # noqa: T201
    return user


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision a pilot laboratory tenant")
    parser.add_argument("--lab-name", required=True)
    parser.add_argument("--lab-city", default="Pilot")
    parser.add_argument("--tier", default="growth", choices=["starter", "growth", "enterprise"])
    parser.add_argument("--admin-email", required=True)
    parser.add_argument("--admin-password", default=os.getenv("PILOT_ADMIN_PASSWORD"))
    parser.add_argument("--admin-name", default="Pilot Lab Administrator")
    parser.add_argument("--reviewer-email", default=None)
    parser.add_argument("--reviewer-password", default=os.getenv("PILOT_REVIEWER_PASSWORD"))
    parser.add_argument("--reviewer-name", default="Pilot Reviewer")
    parser.add_argument("--technician-email", default=None)
    parser.add_argument("--technician-password", default=os.getenv("PILOT_TECHNICIAN_PASSWORD"))
    parser.add_argument("--technician-name", default="Pilot Technician")
    args = parser.parse_args()

    admin_password = _require_password("Administrator", args.admin_password)
    reviewer_password = (
        _require_password("Reviewer", args.reviewer_password) if args.reviewer_email else None
    )
    technician_password = (
        _require_password("Technician", args.technician_password) if args.technician_email else None
    )

    db = SessionLocal()
    try:
        lab = _upsert_lab(db, args.lab_name, args.lab_city)
        sub = _ensure_subscription(db, lab, args.tier)

        admin = _upsert_user(
            db,
            lab=lab,
            role="lab_admin",
            email=args.admin_email,
            name=args.admin_name,
            password=admin_password,
            created_by=None,
        )
        if args.reviewer_email and reviewer_password:
            _upsert_user(
                db,
                lab=lab,
                role="doctor",
                email=args.reviewer_email,
                name=args.reviewer_name,
                password=reviewer_password,
                created_by=admin.id,
            )
        if args.technician_email and technician_password:
            _upsert_user(
                db,
                lab=lab,
                role="technician",
                email=args.technician_email,
                name=args.technician_name,
                password=technician_password,
                created_by=admin.id,
            )

        log_action(
            db,
            action="provision_pilot_tenant",
            resource_type="lab",
            resource_id=lab.id,
            user_role="system",
            lab_id=lab.id,
            details={
                "tier": sub.tier,
                "roles": [
                    role
                    for role, present in (
                        ("lab_admin", True),
                        ("doctor", bool(args.reviewer_email)),
                        ("technician", bool(args.technician_email)),
                    )
                    if present
                ],
            },
        )
        db.commit()
        print("pilot tenant provisioning complete")  # noqa: T201
        print(f"lab_id={lab.id} subscription_id={sub.id} tier={sub.tier}")  # noqa: T201
        print(f"release_tenant_id={lab.id}")  # noqa: T201
        return 0
    except Exception as exc:
        db.rollback()
        print(f"provisioning failed: {type(exc).__name__}: {exc}", file=sys.stderr)  # noqa: T201
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
