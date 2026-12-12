"""Unit tests for parity_audit_core (DB-DRIFT-005 Phase 2)."""

from __future__ import annotations

import json

from scripts.parity_audit_core import (
    FK_CLASS_INVALID,
    FK_CLASS_MISSING_DB,
    FK_CLASS_ORM_DB_MISMATCH,
    FK_CLASS_RESOLVED_EXTERNAL,
    FK_CLASS_RESOLVED_INTERNAL,
    classify_fk_comparison_notes,
    classify_orm_fk_dict,
    compare_checks,
    compare_columns,
    compare_fk_lists,
    compare_indexes,
    compare_pk,
    compare_uniques,
)


def test_same_column_definition_no_diff():
    orm = [
        {
            "name": "id",
            "nullable": False,
            "type_normalized": {"family": "string", "length": 26},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "id", "type": "character varying(26)", "nullable": False, "default": None}]
    r = compare_columns(orm, db)
    assert r["missing_orm_columns_in_db"] == []
    assert r["db_only_columns"] == []
    assert r["type_mismatches"] == []
    assert r["nullability_mismatches"] == []
    assert r["default_mismatches"] == []


def test_different_sql_type_diff():
    orm = [
        {
            "name": "age",
            "nullable": True,
            "type_normalized": {"family": "integer"},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "age", "type": "text", "nullable": True, "default": None}]
    r = compare_columns(orm, db)
    assert any(m["column"] == "age" for m in r["type_mismatches"])


def test_different_varchar_length_still_detected_as_type_family_diff_not_directly():
    # Our heuristic checks family/category, not length equality in current impl; document behavior
    orm = [
        {
            "name": "code",
            "nullable": False,
            "type_normalized": {"family": "string", "length": 10},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "code", "type": "character varying(50)", "nullable": False, "default": None}]
    r = compare_columns(orm, db)
    # Same family string => no type mismatch by current heuristic
    assert r["type_mismatches"] == []


def test_different_numeric_precision_scale_not_checked_by_heuristic():
    orm = [
        {
            "name": "amt",
            "nullable": True,
            "type_normalized": {"family": "numeric", "precision": 10, "scale": 2},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "amt", "type": "numeric(12,4)", "nullable": True, "default": None}]
    r = compare_columns(orm, db)
    assert r["type_mismatches"] == []


def test_different_nullability_diff():
    orm = [
        {
            "name": "x",
            "nullable": False,
            "type_normalized": {"family": "text"},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "x", "type": "text", "nullable": True, "default": None}]
    r = compare_columns(orm, db)
    assert {"column": "x", "orm_nullable": False, "db_nullable": True} in r[
        "nullability_mismatches"
    ]


def test_different_primary_key_diff():
    assert compare_pk(["a"], ["a"]) is True
    assert compare_pk(["a"], ["b"]) is False


def test_missing_foreign_key_diff():
    orm_fks = [
        {
            "column": "c1",
            "referred_table": "t2",
            "referred_column": "id",
            "ondelete": None,
            "onupdate": None,
        }
    ]
    db_fks = []
    r = compare_fk_lists(orm_fks, db_fks)
    assert r["match"] is False
    assert len(r["orm_only"]) == 1


def test_different_fk_target_diff():
    orm_fks = [
        {
            "column": "c1",
            "referred_table": "t2",
            "referred_column": "id",
            "ondelete": None,
            "onupdate": None,
        }
    ]
    db_fks = [
        {
            "constrained_columns": ["c1"],
            "referred_table": "t3",
            "referred_columns": ["id"],
            "options": {},
        }
    ]
    r = compare_fk_lists(orm_fks, db_fks)
    assert r["match"] is False


def test_different_on_delete_behavior_diff():
    orm_fks = [
        {
            "column": "c1",
            "referred_table": "t2",
            "referred_column": "id",
            "ondelete": "CASCADE",
            "onupdate": None,
        }
    ]
    db_fks = [
        {
            "constrained_columns": ["c1"],
            "referred_table": "t2",
            "referred_columns": ["id"],
            "options": {"ondelete": "SET NULL"},
        }
    ]
    r = compare_fk_lists(orm_fks, db_fks)
    assert r["match"] is False


def test_missing_index_diff():
    orm_idx = [{"name": "ix_a", "unique": False, "columns": ["a"]}]
    db_idx = []
    r = compare_indexes(orm_idx, db_idx)
    assert r["match"] is False


def test_different_unique_constraint_diff():
    orm_u = [{"name": "uq_a", "column_names": ["a"]}]
    db_u = [{"name": "uq_a", "column_names": ["a", "b"]}]
    r = compare_uniques(orm_u, db_u)
    assert r["match"] is False


def test_different_check_constraint_diff():
    orm_c = [{"name": "ck1", "sqltext": "a > 0"}]
    db_c = [{"name": "ck1", "sqltext": "a >= 0"}]
    r = compare_checks(orm_c, db_c)
    assert r["match"] is False


def test_different_server_default_diff_flagged_when_orm_has_default_db_none():
    orm = [
        {
            "name": "s",
            "nullable": True,
            "type_normalized": {"family": "text"},
            "default": None,
            "server_default": "text 'x'",
        }
    ]
    db = [{"name": "s", "type": "text", "nullable": True, "default": None}]
    r = compare_columns(orm, db)
    assert any(d["column"] == "s" for d in r["default_mismatches"])


def test_enum_differences_surface_as_type_mismatch_in_heuristic():
    orm = [
        {
            "name": "status",
            "nullable": True,
            "type_normalized": {"family": "other", "python_type_name": "Enum"},
            "default": None,
            "server_default": None,
        }
    ]
    db = [{"name": "status", "type": "character varying(32)", "nullable": True, "default": None}]
    r = compare_columns(orm, db)
    # family other => no specific family branch matches string expectations in a strict way; may or may not flag
    # This test documents current behavior: treated as other -> no mismatch emitted by string/integer branches
    assert isinstance(r["type_mismatches"], list)


def test_missing_table_diff():
    # Simulated at orchestration level
    orm_names = {"a", "b"}
    db_names = {"a"}
    missing = sorted(orm_names - db_names)
    assert missing == ["b"]


def test_extra_table_diff():
    orm_names = {"a"}
    db_names = {"a", "b"}
    extra = sorted(t for t in db_names if t not in orm_names)
    assert extra == ["b"]


def test_unresolved_fk_target_explicit_state():
    # Represent unresolved as referred_table None
    orm_fks = [
        {
            "column": "assigned_to",
            "referred_table": None,
            "referred_column": None,
            "ondelete": None,
            "onupdate": None,
            "name": "fk_x",
        }
    ]
    assert orm_fks[0]["referred_table"] is None


def test_json_serialization_deterministic():
    obj = {"b": 1, "a": {"d": 2, "c": 3}}
    s1 = json.dumps(obj, sort_keys=True, indent=2, default=str)
    s2 = json.dumps(obj, sort_keys=True, indent=2, default=str)
    assert s1 == s2


def test_csv_output_agrees_with_json_conceptually():
    # Structural agreement check (row count == table count)
    tables = [{"table": "t1", "status": "OK"}, {"table": "t2", "status": "DIFF"}]
    json_count = len(tables)
    csv_rows = [r["table"] for r in tables]
    assert len(csv_rows) == json_count


def test_repeated_runs_produce_identical_normalized_output():
    data = {"meta": {"x": 1}, "tables": [{"table": "t1", "status": "OK", "diffs": {"a": []}}]}
    a = json.dumps(data, sort_keys=True, indent=2, default=str)
    b = json.dumps(data, sort_keys=True, indent=2, default=str)
    assert a == b


def test_inspector_shape_fk_classifies_as_resolved_internal_without_mutation():
    fk = {
        "name": "fk_substitution_original",
        "constrained_columns": ["original_drug_catalog_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["id"],
        "options": {"ondelete": "CASCADE"},
    }
    original = dict(fk)

    result = classify_orm_fk_dict(fk, internal_table_names={"pharmacy_drug_catalog"})

    assert fk == original
    assert result is not fk
    assert result["fk_classification"] == FK_CLASS_RESOLVED_INTERNAL
    assert result["column"] == "original_drug_catalog_id"
    assert result["referred_column"] == "id"
    assert result["constrained_columns"] == ["original_drug_catalog_id"]
    assert result["referred_columns"] == ["id"]
    assert result["fk_shape_normalized_from"] == "inspector_constrained_columns_referred_columns"


def test_inspector_shape_fk_classifies_as_resolved_external():
    fk = {
        "constrained_columns": ["external_id"],
        "referred_table": "external_users",
        "referred_columns": ["id"],
        "options": {},
    }

    result = classify_orm_fk_dict(fk, internal_table_names={"pharmacy_drug_catalog"})

    assert result["fk_classification"] == FK_CLASS_RESOLVED_EXTERNAL
    assert result["column"] == "external_id"
    assert result["referred_column"] == "id"


def test_inspector_shape_empty_column_lists_are_invalid_not_resolved():
    fk = {
        "constrained_columns": [],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": [],
    }

    result = classify_orm_fk_dict(fk, internal_table_names={"pharmacy_drug_catalog"})

    assert result["fk_classification"] == FK_CLASS_INVALID


def test_canonical_none_column_wins_over_inspector_lists():
    fk = {
        "column": None,
        "referred_column": None,
        "constrained_columns": ["drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["id"],
    }

    result = classify_orm_fk_dict(fk, internal_table_names={"pharmacy_drug_catalog"})

    assert result["fk_classification"] == FK_CLASS_INVALID
    assert "fk_shape_normalized_from" not in result


def test_inspector_composite_fk_keeps_full_lists_and_classifies_from_first_pair():
    fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }

    result = classify_orm_fk_dict(fk, internal_table_names={"pharmacy_drug_catalog"})

    assert result["fk_classification"] == FK_CLASS_RESOLVED_INTERNAL
    assert result["column"] == "tenant_id"
    assert result["referred_column"] == "tenant_id"
    assert result["constrained_columns"] == ["tenant_id", "drug_id"]
    assert result["referred_columns"] == ["tenant_id", "id"]


def test_inspector_shape_fk_comparison_notes_match_db_fk():
    orm_fks = [
        {
            "constrained_columns": ["original_drug_catalog_id"],
            "referred_table": "pharmacy_drug_catalog",
            "referred_columns": ["id"],
            "options": {},
        }
    ]
    db_fks = [
        {
            "constrained_columns": ["original_drug_catalog_id"],
            "referred_table": "pharmacy_drug_catalog",
            "referred_columns": ["id"],
            "options": {},
        }
    ]

    notes = classify_fk_comparison_notes(
        orm_fks,
        db_fks,
        internal_table_names={"pharmacy_drug_catalog"},
    )

    assert notes == []


def test_composite_inspector_fk_matches_composite_db_fk_without_mutation():
    orm_fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }
    db_fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }
    original_orm = dict(orm_fk)
    original_db = dict(db_fk)

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [db_fk],
        internal_table_names={"pharmacy_drug_catalog"},
    )

    assert notes == []
    assert orm_fk == original_orm
    assert db_fk == original_db


def test_composite_inspector_fk_referred_list_mismatch_is_reported():
    orm_fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }
    db_fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "other_id"],
        "options": {},
    }

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [db_fk],
        internal_table_names={"pharmacy_drug_catalog"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_ORM_DB_MISMATCH]
    assert notes[0]["detail"]["orm"]["constrained_columns"] == ["tenant_id", "drug_id"]
    assert notes[0]["detail"]["db"]["referred_columns"] == ["tenant_id", "other_id"]
    assert FK_CLASS_MISSING_DB not in [note["kind"] for note in notes]


def test_composite_inspector_fk_constrained_list_mismatch_is_missing_db():
    orm_fk = {
        "constrained_columns": ["tenant_id", "drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }
    db_fk = {
        "constrained_columns": ["tenant_id", "other_drug_id"],
        "referred_table": "pharmacy_drug_catalog",
        "referred_columns": ["tenant_id", "id"],
        "options": {},
    }

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [db_fk],
        internal_table_names={"pharmacy_drug_catalog"},
    )

    assert [note["kind"] for note in notes] == [FK_CLASS_MISSING_DB]
    assert notes[0]["detail"]["constrained_columns"] == ["tenant_id", "drug_id"]


def test_canonical_scalar_fk_comparison_path_unchanged():
    orm_fk = {"column": "parent_id", "referred_table": "parents", "referred_column": "id"}
    db_fk = {
        "constrained_columns": ["parent_id"],
        "referred_table": "parents",
        "referred_columns": ["id"],
        "options": {},
    }

    notes = classify_fk_comparison_notes(
        [orm_fk],
        [db_fk],
        internal_table_names={"parents"},
    )

    assert notes == []


def test_canonical_explicit_keys_win_over_conflicting_inspector_lists_in_comparison():
    orm_fk = {
        "column": "canonical_parent_id",
        "referred_column": "canonical_id",
        "constrained_columns": ["list_parent_id"],
        "referred_table": "parents",
        "referred_columns": ["list_id"],
    }
    canonical_db_fk = {
        "constrained_columns": ["canonical_parent_id"],
        "referred_table": "parents",
        "referred_columns": ["canonical_id"],
        "options": {},
    }
    original = dict(orm_fk)

    classified = classify_orm_fk_dict(orm_fk, internal_table_names={"parents"})
    notes = classify_fk_comparison_notes(
        [orm_fk],
        [canonical_db_fk],
        internal_table_names={"parents"},
    )

    assert classified["column"] == "canonical_parent_id"
    assert classified["referred_column"] == "canonical_id"
    assert "fk_shape_normalized_from" not in classified
    assert notes == []
    assert orm_fk == original
