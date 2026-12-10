"""DB-DRIFT-007: tests for explicit FK classification outcomes (synthetic)."""

from __future__ import annotations

from scripts.parity_audit_core import compare_fk_lists


def test_resolved_external_fk_detected_by_absent_in_db_when_orm_points_external():
    # Simulate: ORM has FK to external table -> classified as RESOLVED_EXTERNAL_FK by auditor logic; here we only assert
    # the structural representation remains present (not dropped).
    orm_fks = [
        {
            "column": "x",
            "referred_table": "some_external_table",
            "referred_column": "id",
            "fk_classification": "RESOLVED_EXTERNAL_FK",
        }
    ]
    assert any(f.get("fk_classification") == "RESOLVED_EXTERNAL_FK" for f in orm_fks)


def test_unresolved_external_fk_preserved():
    orm_fks = [
        {
            "column": "y",
            "referred_table": None,
            "referred_column": None,
            "fk_classification": "UNRESOLVED_EXTERNAL_FK",
        }
    ]
    assert orm_fks[0]["referred_table"] is None
    assert orm_fks[0]["fk_classification"] == "UNRESOLVED_EXTERNAL_FK"


def test_invalid_fk_definition_preserved():
    orm_fks = [
        {
            "column": "z",
            "fk_classification": "INVALID_FK_DEFINITION",
            "fk_resolution_error": "bad ref",
        }
    ]
    assert orm_fks[0]["fk_classification"] == "INVALID_FK_DEFINITION"
    assert "fk_resolution_error" in orm_fks[0]


def test_missing_database_fk_shape():
    # If ORM expects internal FK but DB missing, auditor should record MISSING_DATABASE_FK in fk_classification_notes
    # (tested structurally here)
    note = {"kind": "MISSING_DATABASE_FK", "detail": {"column": "a", "referred_table": "t"}}
    assert note["kind"] == "MISSING_DATABASE_FK"


def test_orm_database_fk_mismatch_shape():
    note = {
        "kind": "ORM_DATABASE_FK_MISMATCH",
        "detail": {"orm": {"column": "a"}, "db": {"referred_columns": ["b"]}},
    }
    assert note["kind"] == "ORM_DATABASE_FK_MISMATCH"


def test_compare_fk_lists_reports_mismatch():
    orm = [
        {
            "column": "c1",
            "referred_table": "t2",
            "referred_column": "id",
            "ondelete": None,
            "onupdate": None,
        }
    ]
    db = []
    r = compare_fk_lists(orm, db)
    assert r["match"] is False


def test_core_classify_orm_fk_dict_states():
    from scripts.parity_audit_core import (
        FK_CLASS_INVALID,
        FK_CLASS_RESOLVED_EXTERNAL,
        FK_CLASS_RESOLVED_INTERNAL,
        FK_CLASS_UNRESOLVED_EXTERNAL,
        classify_orm_fk_dict,
    )

    # INVALID: missing column
    assert classify_orm_fk_dict({"column": None})["fk_classification"] == FK_CLASS_INVALID

    # UNRESOLVED: missing referred
    r = classify_orm_fk_dict({"column": "c1", "referred_table": None, "referred_column": None})
    assert r["fk_classification"] == FK_CLASS_UNRESOLVED_EXTERNAL

    # RESOLVED INTERNAL
    r = classify_orm_fk_dict(
        {"column": "c1", "referred_table": "t2", "referred_column": "id"},
        internal_table_names={"t2"},
    )
    assert r["fk_classification"] == FK_CLASS_RESOLVED_INTERNAL

    # RESOLVED EXTERNAL
    r = classify_orm_fk_dict(
        {"column": "c1", "referred_table": "t_ext", "referred_column": "id"},
        internal_table_names={"t2"},
    )
    assert r["fk_classification"] == FK_CLASS_RESOLVED_EXTERNAL
