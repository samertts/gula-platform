"""Deterministic FK classification matrix for the parity auditor core helpers.

All fixtures in this module are synthetic. No live database, ORM metadata import,
migration, or operational connection is required.
"""

from __future__ import annotations

import pytest

from scripts.parity_audit_core import (
    FK_CLASS_INVALID,
    FK_CLASS_MISSING_DB,
    FK_CLASS_NOT_VERIFIED,
    FK_CLASS_ORM_DB_MISMATCH,
    FK_CLASS_RESOLVED_EXTERNAL,
    FK_CLASS_RESOLVED_INTERNAL,
    FK_CLASS_UNKNOWN,
    FK_CLASS_UNRESOLVED_EXTERNAL,
    classify_fk_comparison_notes,
    classify_orm_fk_dict,
)

ALL_FK_CLASSES = (
    FK_CLASS_RESOLVED_INTERNAL,
    FK_CLASS_RESOLVED_EXTERNAL,
    FK_CLASS_UNRESOLVED_EXTERNAL,
    FK_CLASS_INVALID,
    FK_CLASS_MISSING_DB,
    FK_CLASS_ORM_DB_MISMATCH,
    FK_CLASS_UNKNOWN,
    FK_CLASS_NOT_VERIFIED,
)


@pytest.mark.parametrize(
    ("orm_fk", "internal_table_names", "expected"),
    [
        ({"column": None}, set(), FK_CLASS_INVALID),
        ({"column": ""}, set(), FK_CLASS_INVALID),
        (
            {"column": "parent_id", "referred_table": None, "referred_column": None},
            {"parents"},
            FK_CLASS_UNRESOLVED_EXTERNAL,
        ),
        (
            {"column": "parent_id", "referred_table": "parents", "referred_column": None},
            {"parents"},
            FK_CLASS_UNRESOLVED_EXTERNAL,
        ),
        (
            {"column": "parent_id", "referred_table": "parents", "referred_column": "id"},
            {"parents"},
            FK_CLASS_RESOLVED_INTERNAL,
        ),
        (
            {"column": "external_id", "referred_table": "external_users", "referred_column": "id"},
            {"parents"},
            FK_CLASS_RESOLVED_EXTERNAL,
        ),
        (
            {"column": "parent_id", "referred_table": "parents", "referred_column": "id"},
            set(),
            FK_CLASS_RESOLVED_EXTERNAL,
        ),
    ],
)
def test_classify_orm_fk_dict_matrix(
    orm_fk: dict[str, object],
    internal_table_names: set[str],
    expected: str,
) -> None:
    original = dict(orm_fk)

    result = classify_orm_fk_dict(orm_fk, internal_table_names=internal_table_names)

    assert result["fk_classification"] == expected
    assert orm_fk == original
    assert result is not orm_fk


@pytest.mark.parametrize("classification", ALL_FK_CLASSES)
def test_explicit_fk_classification_is_preserved(classification: str) -> None:
    fk = {
        "column": "parent_id",
        "referred_table": "parents",
        "referred_column": "id",
        "fk_classification": classification,
    }

    result = classify_orm_fk_dict(fk, internal_table_names={"parents"})

    assert result["fk_classification"] == classification


@pytest.mark.parametrize(
    ("inspector_fk", "internal_table_names", "expected"),
    [
        (
            {
                "constrained_columns": ["parent_id"],
                "referred_table": "parents",
                "referred_columns": ["id"],
            },
            {"parents"},
            FK_CLASS_RESOLVED_INTERNAL,
        ),
        (
            {
                "constrained_columns": ["external_id"],
                "referred_table": "external_users",
                "referred_columns": ["id"],
            },
            {"parents"},
            FK_CLASS_RESOLVED_EXTERNAL,
        ),
        (
            {
                "constrained_columns": [],
                "referred_table": "parents",
                "referred_columns": [],
            },
            {"parents"},
            FK_CLASS_INVALID,
        ),
    ],
)
def test_classify_inspector_shape_fk_matrix(
    inspector_fk: dict[str, object],
    internal_table_names: set[str],
    expected: str,
) -> None:
    original = dict(inspector_fk)

    result = classify_orm_fk_dict(inspector_fk, internal_table_names=internal_table_names)

    assert result["fk_classification"] == expected
    assert inspector_fk == original
    assert result is not inspector_fk


def test_inspector_shape_internal_fk_without_database_fk_emits_missing_database_note() -> None:
    inspector_fk = {
        "constrained_columns": ["parent_id"],
        "referred_table": "parents",
        "referred_columns": ["id"],
    }

    notes = classify_fk_comparison_notes(
        [inspector_fk],
        [],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_MISSING_DB]
    assert notes[0]["detail"]["column"] == "parent_id"
    assert notes[0]["detail"]["constrained_columns"] == ["parent_id"]


def _db_fk(
    *,
    column: str = "parent_id",
    referred_table: str = "parents",
    referred_columns: list[str] | None = None,
) -> dict[str, object]:
    return {
        "constrained_columns": [column],
        "referred_table": referred_table,
        "referred_columns": referred_columns if referred_columns is not None else ["id"],
        "options": {},
    }


@pytest.mark.parametrize(
    ("orm_fk", "db_fks", "expected_kinds"),
    [
        (
            {
                "constrained_columns": ["tenant_id", "drug_id"],
                "referred_table": "parents",
                "referred_columns": ["tenant_id", "id"],
            },
            [
                {
                    "constrained_columns": ["tenant_id", "drug_id"],
                    "referred_table": "parents",
                    "referred_columns": ["tenant_id", "id"],
                }
            ],
            [],
        ),
        (
            {
                "constrained_columns": ["tenant_id", "drug_id"],
                "referred_table": "parents",
                "referred_columns": ["tenant_id", "id"],
            },
            [
                {
                    "constrained_columns": ["tenant_id", "drug_id"],
                    "referred_table": "parents",
                    "referred_columns": ["tenant_id", "other_id"],
                }
            ],
            [FK_CLASS_ORM_DB_MISMATCH],
        ),
        (
            {
                "constrained_columns": ["tenant_id", "drug_id"],
                "referred_table": "parents",
                "referred_columns": ["tenant_id", "id"],
            },
            [
                {
                    "constrained_columns": ["tenant_id", "other_drug_id"],
                    "referred_table": "parents",
                    "referred_columns": ["tenant_id", "id"],
                }
            ],
            [FK_CLASS_MISSING_DB],
        ),
        (
            {"column": "parent_id", "referred_table": "parents", "referred_column": "id"},
            [_db_fk()],
            [],
        ),
        (
            {
                "column": "canonical_parent_id",
                "referred_column": "canonical_id",
                "constrained_columns": ["list_parent_id"],
                "referred_table": "parents",
                "referred_columns": ["list_id"],
            },
            [
                {
                    "constrained_columns": ["canonical_parent_id"],
                    "referred_table": "parents",
                    "referred_columns": ["canonical_id"],
                }
            ],
            [],
        ),
    ],
)
def test_fk_comparison_note_matrix(
    orm_fk: dict,
    db_fks: list[dict],
    expected_kinds: list[str],
) -> None:
    original_orm = dict(orm_fk)
    original_db = [dict(fk) for fk in db_fks]

    notes = classify_fk_comparison_notes(
        [orm_fk],
        db_fks,
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == expected_kinds
    assert orm_fk == original_orm
    assert db_fks == original_db


def test_internal_fk_with_exact_database_match_emits_no_note() -> None:
    orm_fk = {"column": "parent_id", "referred_table": "parents", "referred_column": "id"}

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [_db_fk()],
        internal_table_names={"parents"},
    )

    assert notes == []


def test_internal_fk_without_database_fk_emits_missing_database_note() -> None:
    orm_fk = {"column": "parent_id", "referred_table": "parents", "referred_column": "id"}

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_MISSING_DB]
    assert notes[0]["detail"]["column"] == "parent_id"


def test_internal_fk_with_different_referred_column_emits_mismatch_note() -> None:
    orm_fk = {"column": "parent_id", "referred_table": "parents", "referred_column": "id"}

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [_db_fk(referred_columns=["other_id"])],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_ORM_DB_MISMATCH]
    assert notes[0]["detail"]["orm"]["fk_classification"] == FK_CLASS_RESOLVED_INTERNAL
    assert notes[0]["detail"]["db"]["referred_columns"] == ["other_id"]


def test_external_fk_is_reported_without_being_treated_as_missing_database_fk() -> None:
    orm_fk = {
        "column": "external_id",
        "referred_table": "external_users",
        "referred_column": "id",
    }

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_RESOLVED_EXTERNAL]
    assert notes[0]["detail"]["fk_classification"] == FK_CLASS_RESOLVED_EXTERNAL


def test_unresolved_and_invalid_fks_emit_distinct_notes() -> None:
    unresolved = {
        "column": "parent_id",
        "referred_table": "parents",
        "referred_column": None,
    }
    invalid = {"column": None}

    notes = classify_fk_comparison_notes(
        [unresolved, invalid],
        [],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [
        FK_CLASS_UNRESOLVED_EXTERNAL,
        FK_CLASS_INVALID,
    ]


def test_unclassified_explicit_state_emits_unknown_note() -> None:
    fk = {
        "column": "parent_id",
        "referred_table": "parents",
        "referred_column": "id",
        "fk_classification": FK_CLASS_NOT_VERIFIED,
    }

    notes = classify_fk_comparison_notes(
        [fk],
        [],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_UNKNOWN]
    assert notes[0]["detail"]["fk_classification"] == FK_CLASS_NOT_VERIFIED


def test_mixed_table_context_classifies_each_fk_independently() -> None:
    internal_fk = {
        "column": "parent_id",
        "referred_table": "parents",
        "referred_column": "id",
    }
    external_fk = {
        "column": "external_id",
        "referred_table": "external_users",
        "referred_column": "id",
    }

    notes = classify_fk_comparison_notes(
        [internal_fk, external_fk],
        [_db_fk()],
        internal_table_names={"parents"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_RESOLVED_EXTERNAL]
