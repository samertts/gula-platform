"""Pure helpers for DB-DRIFT parity comparison (testable without DB/ORM import)."""

from __future__ import annotations

from typing import Any

FK_CLASS_RESOLVED_INTERNAL = "RESOLVED_INTERNAL_FK"
FK_CLASS_RESOLVED_EXTERNAL = "RESOLVED_EXTERNAL_FK"
FK_CLASS_UNRESOLVED_EXTERNAL = "UNRESOLVED_EXTERNAL_FK"
FK_CLASS_INVALID = "INVALID_FK_DEFINITION"
FK_CLASS_MISSING_DB = "MISSING_DATABASE_FK"
FK_CLASS_ORM_DB_MISMATCH = "ORM_DATABASE_FK_MISMATCH"
FK_CLASS_UNKNOWN = "UNKNOWN"
FK_CLASS_NOT_VERIFIED = "NOT_VERIFIED"
FK_SHAPE_NORMALIZED_FROM_INSPECTOR = "inspector_constrained_columns_referred_columns"


def _canonical_fk_shape(orm_fk: dict[str, Any]) -> dict[str, Any]:
    """Copy an FK dict and add canonical scalar keys for Inspector-shaped input.

    SQLAlchemy Inspector emits ``constrained_columns`` and ``referred_columns``
    lists, while the canonical auditor shape uses scalar ``column`` and
    ``referred_column`` keys. The Inspector lists are preserved; scalar aliases
    are derived from their first elements and labeled as a projection. Explicit
    canonical keys (including ``None``) always win, so a canonical
    ``INVALID_FK_DEFINITION`` is never repaired from list metadata.
    """
    out = dict(orm_fk)
    if "column" in out or "referred_column" in out:
        return out
    constrained = out.get("constrained_columns")
    referred = out.get("referred_columns")
    if not isinstance(constrained, (list, tuple)) or not isinstance(referred, (list, tuple)):
        return out
    if not constrained or not referred:
        return out
    out["column"] = constrained[0]
    out["referred_column"] = referred[0]
    out["fk_shape_normalized_from"] = FK_SHAPE_NORMALIZED_FROM_INSPECTOR
    return out


def classify_orm_fk_dict(
    orm_fk: dict[str, Any], *, internal_table_names: set | None = None
) -> dict[str, Any]:
    """Canonical classification for an auditor- or Inspector-shaped ORM FK dict.

    Semantics (canonical):
    - RESOLVED_INTERNAL_FK: referred_table/column resolved and referred_table is in internal_table_names (known ORM set) OR
      explicitly marked internal by caller context.
    - RESOLVED_EXTERNAL_FK: referred_table/column resolved but not in internal_table_names (e.g. external app metadata).
    - UNRESOLVED_EXTERNAL_FK: cannot resolve target (missing table/col or resolution error) — metadata incomplete.
    - INVALID_FK_DEFINITION: structurally invalid definition (e.g. missing parent column context) — not the same as unresolved metadata.
    - MISSING_DATABASE_FK / ORM_DATABASE_FK_MISMATCH / UNKNOWN / NOT_VERIFIED are comparison outcomes (set by comparator), not pure ORM resolution.

    Inspector-shaped input is accepted without mutating the caller's dict. The
    canonical auditor keys are added as first-element projections while the
    original list fields remain intact for full-fidelity comparison.
    """
    internal_table_names = internal_table_names or set()
    out = _canonical_fk_shape(orm_fk)
    # If already classified by a richer source, preserve unless it is a generic placeholder
    existing = out.get("fk_classification")
    if existing in (
        FK_CLASS_RESOLVED_INTERNAL,
        FK_CLASS_RESOLVED_EXTERNAL,
        FK_CLASS_UNRESOLVED_EXTERNAL,
        FK_CLASS_INVALID,
        FK_CLASS_MISSING_DB,
        FK_CLASS_ORM_DB_MISMATCH,
        FK_CLASS_UNKNOWN,
        FK_CLASS_NOT_VERIFIED,
    ):
        return out
    col = out.get("column")
    rtable = out.get("referred_table")
    rcol = out.get("referred_column")
    if not col:
        out["fk_classification"] = FK_CLASS_INVALID
        return out
    if rtable is None or rcol is None:
        # Missing metadata => unresolved/incomplete, not a proven invalid DDL-like shape by itself
        out["fk_classification"] = FK_CLASS_UNRESOLVED_EXTERNAL
        return out
    if rtable in internal_table_names:
        out["fk_classification"] = FK_CLASS_RESOLVED_INTERNAL
    else:
        out["fk_classification"] = FK_CLASS_RESOLVED_EXTERNAL
    return out


def normalize_pg_type_family_from_sqltype_name(python_type_name: str, type_repr: str) -> str:
    # Heuristic aligned with auditor
    tr = (type_repr or "").upper()
    if "VARCHAR" in tr or "CHAR(" in tr or "STRING" in python_type_name.upper():
        # be careful: SQLAlchemy may print VARCHAR
        pass
    if "VARCHAR" in tr or "CHARACTER VARYING" in tr:
        return "string"
    if "TEXT" in tr:
        return "text"
    if "INTEGER" in tr or tr.endswith(" INT") or tr == "INT":
        return "integer"
    if "BOOLEAN" in tr or tr == "BOOL":
        return "boolean"
    if "TIMESTAMP" in tr or "DATETIME" in tr:
        return "datetime"
    if "NUMERIC" in tr or "DECIMAL" in tr:
        return "numeric"
    if "FLOAT" in tr or "REAL" in tr or "DOUBLE" in tr:
        return "float"
    if "DATE" in tr and "TIMESTAMP" not in tr:
        return "date"
    if "JSON" in tr:
        return "json"
    return "other"


def compare_columns(
    orm_cols: list[dict[str, Any]], db_cols: list[dict[str, Any]]
) -> dict[str, Any]:
    """Compare column lists (each item has at least name, nullable; orm has type_normalized/type_repr; db has type/default)."""
    o = {c["name"]: c for c in orm_cols}
    d = {c["name"]: c for c in db_cols}
    missing_orm_in_db = sorted([k for k in o if k not in d])
    db_only = sorted([k for k in d if k not in o])
    type_mismatches = []
    null_mismatches = []
    default_mismatches = []
    for k in sorted(set(o) & set(d)):
        oc, dc = o[k], d[k]
        fam = oc.get("type_normalized", {}).get("family")
        dt = str(dc.get("type", "")).lower()
        if fam == "string":
            if "varchar" not in dt and "character varying" not in dt and "char(" not in dt:
                type_mismatches.append(
                    {
                        "column": k,
                        "orm_family": fam,
                        "orm_len": oc.get("type_normalized", {}).get("length"),
                        "db_type": str(dc.get("type")),
                    }
                )
        elif fam == "text":
            if "text" not in dt:
                type_mismatches.append(
                    {"column": k, "orm_family": fam, "db_type": str(dc.get("type"))}
                )
        elif fam == "integer":
            if "integer" not in dt and dt != "int" and "serial" not in dt:
                type_mismatches.append(
                    {"column": k, "orm_family": fam, "db_type": str(dc.get("type"))}
                )
        elif fam == "boolean":
            if "bool" not in dt:
                type_mismatches.append(
                    {"column": k, "orm_family": fam, "db_type": str(dc.get("type"))}
                )
        elif fam == "datetime":
            if "timestamp" not in dt and "datetime" not in dt:
                type_mismatches.append(
                    {"column": k, "orm_family": fam, "db_type": str(dc.get("type"))}
                )
        elif fam == "numeric":
            if "numeric" not in dt and "decimal" not in dt:
                type_mismatches.append(
                    {"column": k, "orm_family": fam, "db_type": str(dc.get("type"))}
                )
        elif fam == "json" and "json" not in dt and "jsonb" not in dt:
            type_mismatches.append({"column": k, "orm_family": fam, "db_type": str(dc.get("type"))})
        if oc.get("nullable") != dc.get("nullable"):
            null_mismatches.append(
                {"column": k, "orm_nullable": oc.get("nullable"), "db_nullable": dc.get("nullable")}
            )
        oh = oc.get("server_default") or oc.get("default")
        dh = dc.get("default")
        # Preserve distinction: only flag if ORM declares default/server_default but DB shows none.
        if oh and dh is None:
            default_mismatches.append({"column": k, "orm_has_default": True, "db_default": None})
    return {
        "missing_orm_columns_in_db": missing_orm_in_db,
        "db_only_columns": db_only,
        "type_mismatches": type_mismatches,
        "nullability_mismatches": null_mismatches,
        "default_mismatches": default_mismatches,
    }


def compare_pk(orm_pk: list[str], db_pk: list[str]) -> bool:
    return list(orm_pk) == list(db_pk)


def compare_fk_lists(orm_fks: list[dict[str, Any]], db_fks: list[dict[str, Any]]) -> dict[str, Any]:
    # Normalize for comparison
    def norm_orm(f):
        return (
            f.get("column"),
            f.get("referred_table"),
            f.get("referred_column"),
            f.get("ondelete"),
            f.get("onupdate"),
        )

    def norm_db(f):
        cols = tuple(f.get("constrained_columns") or [])
        rcols = tuple(f.get("referred_columns") or [])
        opts = f.get("options") or {}
        return (cols, f.get("referred_table"), rcols, opts.get("ondelete"), opts.get("onupdate"))

    oset = {norm_orm(f) for f in orm_fks}
    dset = {norm_db(f) for f in db_fks}
    return {
        "orm_only": sorted([list(x) for x in oset - dset], key=str),
        "db_only": sorted([list(x) for x in dset - oset], key=str),
        "match": oset == dset,
    }


def classify_fk_comparison_notes(
    orm_fks: list[dict[str, Any]],
    db_fks: list[dict[str, Any]],
    *,
    internal_table_names: set | None = None,
) -> list[dict[str, Any]]:
    """Canonical FK classification notes for a table pair (pure).

    Inspector-shaped ORM FKs are compared by their full ordered constrained and
    referred column lists. Canonical scalar FKs keep the existing scalar path,
    and explicit canonical keys always win over any list metadata present.
    """
    internal_table_names = internal_table_names or set()
    notes: list[dict[str, Any]] = []

    def _column_lists(fk: dict[str, Any]) -> tuple[tuple[Any, ...], tuple[Any, ...]] | None:
        constrained = fk.get("constrained_columns")
        referred = fk.get("referred_columns")
        if not isinstance(constrained, (list, tuple)) or not isinstance(referred, (list, tuple)):
            return None
        return tuple(constrained), tuple(referred)

    for f in orm_fks or []:
        cf = classify_orm_fk_dict(f, internal_table_names=internal_table_names)
        cls = cf.get("fk_classification")
        if cls == FK_CLASS_RESOLVED_EXTERNAL:
            notes.append({"kind": FK_CLASS_RESOLVED_EXTERNAL, "detail": cf})
        elif cls == FK_CLASS_UNRESOLVED_EXTERNAL:
            notes.append({"kind": FK_CLASS_UNRESOLVED_EXTERNAL, "detail": cf})
        elif cls == FK_CLASS_INVALID:
            notes.append({"kind": FK_CLASS_INVALID, "detail": cf})
        elif cls == FK_CLASS_RESOLVED_INTERNAL:
            found = False
            mismatch = False
            orm_lists = (
                _column_lists(cf)
                if cf.get("fk_shape_normalized_from") == FK_SHAPE_NORMALIZED_FROM_INSPECTOR
                else None
            )
            for dbf in db_fks or []:
                if dbf.get("referred_table") != cf.get("referred_table"):
                    continue
                db_lists = _column_lists(dbf)
                if orm_lists is not None and db_lists is not None:
                    if db_lists[0] != orm_lists[0]:
                        continue
                    if db_lists[1] != orm_lists[1]:
                        notes.append(
                            {"kind": FK_CLASS_ORM_DB_MISMATCH, "detail": {"orm": cf, "db": dbf}}
                        )
                        mismatch = True
                    else:
                        found = True
                elif list(dbf.get("constrained_columns") or []) == [cf.get("column")]:
                    if list(dbf.get("referred_columns") or []) != [cf.get("referred_column")]:
                        notes.append(
                            {"kind": FK_CLASS_ORM_DB_MISMATCH, "detail": {"orm": cf, "db": dbf}}
                        )
                        mismatch = True
                    else:
                        found = True
            if mismatch:
                pass
            elif not found and (
                not internal_table_names or cf.get("referred_table") in internal_table_names
            ):
                notes.append({"kind": FK_CLASS_MISSING_DB, "detail": cf})
            elif not found:
                notes.append(
                    {
                        "kind": FK_CLASS_UNKNOWN,
                        "detail": {
                            "reason": "no matching db fk found; target not in internal set context",
                            "orm": cf,
                        },
                    }
                )
        else:
            notes.append({"kind": FK_CLASS_UNKNOWN, "detail": cf})
    return notes


def compare_indexes(
    orm_indexes: list[dict[str, Any]], db_indexes: list[dict[str, Any]]
) -> dict[str, Any]:
    def norm(f):
        return (f.get("name"), bool(f.get("unique")), tuple(f.get("columns") or []))

    oset = {norm(f) for f in orm_indexes}
    dset = {norm(f) for f in db_indexes}
    return {
        "orm_only": sorted([list(x) for x in oset - dset], key=str),
        "db_only": sorted([list(x) for x in dset - oset], key=str),
        "match": oset == dset,
    }


def compare_uniques(orm_uniques: list[Any], db_uniques: list[Any]) -> dict[str, Any]:
    # orm may not extract uniques separately in current snapshot; treat as lists of dicts or names
    def norm(u):
        if isinstance(u, dict):
            return (u.get("name"), tuple(u.get("column_names") or u.get("columns") or []))
        return (None, tuple(u) if isinstance(u, (list, tuple)) else (u,))

    oset = {norm(u) for u in (orm_uniques or [])}
    dset = {norm(u) for u in (db_uniques or [])}
    return {
        "orm_only": sorted([list(x) for x in oset - dset], key=str),
        "db_only": sorted([list(x) for x in dset - oset], key=str),
        "match": oset == dset,
    }


def compare_checks(orm_checks: list[Any], db_checks: list[Any]) -> dict[str, Any]:
    def norm(u):
        if isinstance(u, dict):
            return (u.get("name"), str(u.get("sqltext") or u.get("expression") or ""))
        return (None, str(u))

    oset = {norm(u) for u in (orm_checks or [])}
    dset = {norm(u) for u in (db_checks or [])}
    return {
        "orm_only": sorted([list(x) for x in oset - dset], key=str),
        "db_only": sorted([list(x) for x in dset - oset], key=str),
        "match": oset == dset,
    }
