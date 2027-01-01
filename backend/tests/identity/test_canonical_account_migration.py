"""PostgreSQL checks for the canonical one-human-account invariant."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, inspect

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
