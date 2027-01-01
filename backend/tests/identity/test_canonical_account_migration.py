"""PostgreSQL checks for the canonical one-human-account invariant."""

from __future__ import annotations

import os
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app._compat import UTC
from app.identity.models.account import Account, AccountType
from app.identity.models.identity import IdentityRecord, IdentityType
from app.identity.models.person import Person

pytestmark = pytest.mark.integration


def test_canonical_account_constraints_are_installed_on_postgresql() -> None:
    database_url = os.getenv("MIGRATION_DATABASE_URL")
    if not database_url:
        pytest.skip("MIGRATION_DATABASE_URL is required for live migration schema checks")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"niam_accounts", "niam_identities", "niam_persons"}.issubset(tables)

        account_uniques = {
            item.get("name") for item in inspector.get_unique_constraints("niam_accounts")
        }
        assert "uq_niam_accounts_person_id" in account_uniques

        identity_uniques = {
            item.get("name") for item in inspector.get_unique_constraints("niam_identities")
        }
        assert "uq_niam_identities_id_person_id" in identity_uniques

        account_checks = {
            item.get("name"): item.get("sqltext")
            for item in inspector.get_check_constraints("niam_accounts")
        }
        assert "ck_niam_accounts_person_type_consistency" in account_checks
        assert "human" in (account_checks["ck_niam_accounts_person_type_consistency"] or "")

        account_foreign_keys = {
            item.get("name"): item for item in inspector.get_foreign_keys("niam_accounts")
        }
        composite = account_foreign_keys.get("fk_niam_accounts_identity_person")
        assert composite is not None
        assert composite["constrained_columns"] == ["identity_id", "person_id"]
        assert composite["referred_columns"] == ["id", "person_id"]
        assert composite["referred_table"] == "niam_identities"

        account_indexes = {
            item.get("name") for item in inspector.get_indexes("niam_accounts")
        }
        assert "ix_niam_accounts_person_id" not in account_indexes
    finally:
        engine.dispose()


def test_person_account_constraints_reject_mismatched_identity_and_nonhuman_person() -> None:
    database_url = os.getenv("MIGRATION_DATABASE_URL")
    if not database_url:
        pytest.skip("MIGRATION_DATABASE_URL is required for live migration schema checks")

    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            person_a = Person(
                uuid=str(uuid4()),
                given_name="Synthetic",
                family_name="PersonA",
                is_active=True,
                is_deceased=False,
            )
            person_b = Person(
                uuid=str(uuid4()),
                given_name="Synthetic",
                family_name="PersonB",
                is_active=True,
                is_deceased=False,
            )
            session.add_all([person_a, person_b])
            session.flush()

            identity_a = IdentityRecord(
                uuid=str(uuid4()),
                person_id=person_a.id,
                identity_type=IdentityType.citizen.value,
                status="active",
                issued_at=datetime.now(UTC),
                is_active=True,
            )
            identity_b = IdentityRecord(
                uuid=str(uuid4()),
                person_id=person_b.id,
                identity_type=IdentityType.citizen.value,
                status="active",
                issued_at=datetime.now(UTC),
                is_active=True,
            )
            session.add_all([identity_a, identity_b])
            session.flush()

            canonical_account = Account(
                uuid=str(uuid4()),
                identity_id=identity_a.id,
                person_id=person_a.id,
                account_type=AccountType.human.value,
                status="active",
                is_active=True,
                is_locked=False,
                failed_login_attempts=0,
                email_verified=False,
                phone_verified=False,
                identity_verified=False,
            )
            session.add(canonical_account)
            session.flush()

            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        Account(
                            uuid=str(uuid4()),
                            identity_id=identity_a.id,
                            person_id=person_b.id,
                            account_type=AccountType.human.value,
                            status="active",
                        )
                    )
                    session.flush()

            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        Account(
                            uuid=str(uuid4()),
                            identity_id=identity_b.id,
                            person_id=person_b.id,
                            account_type=AccountType.service.value,
                            status="active",
                        )
                    )
                    session.flush()

            service_account = Account(
                uuid=str(uuid4()),
                identity_id=identity_b.id,
                person_id=None,
                account_type=AccountType.service.value,
                status="active",
                is_active=True,
                is_locked=False,
            )
            session.add(service_account)
            session.flush()
            assert canonical_account.person_id == person_a.id
            assert service_account.person_id is None
            session.rollback()
    finally:
        engine.dispose()
