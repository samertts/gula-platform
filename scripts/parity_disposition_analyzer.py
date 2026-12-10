#!/usr/bin/env python3
"""Offline analyzer for Wave 04 D schema parity disposition (no DB, no network)."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Ensure repo root on sys.path so "scripts.parity_audit_core" imports work with documented command
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from scripts.parity_audit_core import classify_fk_comparison_notes  # type: ignore

    _FK_CLASSIFIER_IMPORTED = True
except Exception:
    classify_fk_comparison_notes = None  # type: ignore
    _FK_CLASSIFIER_IMPORTED = False

MEM_ADDR_RE = re.compile(r"0x[0-9a-fA-F]+")

REQUIRED_RUNTIME_KEYS = {
    "meta",
    "tables",
}

REQUIRED_TABLE_KEYS = {
    "table",
    "status",
    "orm",
    "db",
    "diffs",
}

REQUIRED_DIFF_KEYS = {
    "missing_orm_columns_in_db",
    "db_only_columns",
    "type_mismatches",
    "nullability_mismatches",
    "default_mismatches",
    "pk_match",
    "fk_counts",
    "orm_fk_unresolved_count",
    "orm_fk_unresolved",
    "db_fk_unresolved_count",
    "fk_classification_notes",
    "index_counts",
    "unique_constraint_diff",
    "unique_orm_only",
    "unique_db_only",
    "check_constraint_diff",
    "check_orm_only",
    "check_db_only",
}

STABLE_MEM_TOKEN = "<MEMADDR>"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def replace_mem_addrs(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: replace_mem_addrs(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [replace_mem_addrs(v) for v in obj]
    if isinstance(obj, tuple):
        return [replace_mem_addrs(v) for v in obj]
    if isinstance(obj, str):
        return MEM_ADDR_RE.sub(STABLE_MEM_TOKEN, obj)
    return obj


def sort_indexes(ix_list: Any) -> Any:
    if not isinstance(ix_list, list):
        return replace_mem_addrs(ix_list)
    # normalize items to stable repr then sort
    out = []
    for item in ix_list:
        out.append(replace_mem_addrs(item))
    with contextlib.suppress(Exception):
        out.sort(key=lambda x: json.dumps(x, sort_keys=True, default=str))
    return out


def detect_report_kind(report_path: Path, data: Any) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(report_path),
        "exists": report_path.exists(),
        "kind": "UNKNOWN",
        "stale": False,
        "reasons": [],
        "has_required_keys": False,
        "note": "",
    }
    if not report_path.exists():
        info["reasons"].append("FILE_NOT_FOUND")
        info["note"] = "Report file does not exist."
        return info
    if not isinstance(data, dict):
        info["reasons"].append("NOT_A_DICT")
        info["note"] = "Top-level JSON is not an object."
        return info
    keys = set(data.keys())
    if "meta" in keys and "tables" in keys:
        # Further check structure
        tables = data.get("tables")
        if isinstance(tables, list) and len(tables) > 0:
            sample = tables[0]
            if isinstance(sample, dict) and "diffs" in sample:
                diffs = sample.get("diffs") or {}
                missing = REQUIRED_DIFF_KEYS - set(diffs.keys())
                if missing:
                    info["kind"] = "PARITY_REPORT_INCOMPLETE"
                    info["stale"] = True
                    info["reasons"].append("MISSING_DIFF_KEYS: " + ",".join(sorted(missing)))
                    info["note"] = (
                        "Looks like parity report shape but missing required diff keys "
                        "(e.g. fk_classification_notes/unresolved fields/unique/check diffs)."
                    )
                    info["has_required_keys"] = False
                    return info
                # Check for memory addresses in defaults (stale style)
                has_mem = False
                for t in tables:
                    for c in (t.get("orm", {}) or {}).get("columns", []) or []:
                        if isinstance(c.get("default"), str) and MEM_ADDR_RE.search(
                            c.get("default") or ""
                        ):
                            has_mem = True
                            break
                    if has_mem:
                        break
                if has_mem:
                    info["kind"] = "PARITY_REPORT_STALE_DEFAULT_REPRS"
                    info["stale"] = True
                    info["reasons"].append("DEFAULT_CONTAINS_MEMORY_ADDRESS_REPR")
                    info["note"] = (
                        "Report contains Python memory-address reprs in defaults (unstable); "
                        "treated as stale/incomplete for authoritative comparison."
                    )
                    info["has_required_keys"] = True
                    return info
                info["kind"] = "PARITY_REPORT_RUNTIME_LIKE"
                info["stale"] = False
                info["reasons"].append("REQUIRED_DIFF_KEYS_PRESENT")
                info["note"] = "Runtime-like parity report with required diff keys present."
                info["has_required_keys"] = True
                return info
        info["kind"] = "PARITY_REPORT_UNKNOWN_SHAPE"
        info["stale"] = True
        info["reasons"].append("UNEXPECTED_TABLES_SHAPE")
        return info
    if "generated_utc" in keys and "sources" in keys and "tables" in keys:
        info["kind"] = "HEURISTIC_CLASSIFICATION_JSON"
        info["stale"] = False
        info["note"] = "Heuristic per-table classification (not per-column authority)."
        info["has_required_keys"] = True
        return info
    info["kind"] = "UNKNOWN"
    info["stale"] = True
    info["reasons"].append("UNRECOGNIZED_TOP_LEVEL_KEYS")
    return info


def normalize_runtime_report(data: dict[str, Any]) -> dict[str, Any]:
    # deep replace mem addresses
    data2 = replace_mem_addrs(data)
    tables = data2.get("tables") or []
    internal_tables: set[str] = set()
    for t in tables:
        tn = t.get("table")
        if tn:
            internal_tables.add(tn)
    for t in tables:
        diffs = t.get("diffs") or {}
        if "index_counts" in diffs:
            diffs["index_counts"] = replace_mem_addrs(diffs["index_counts"])
        if _FK_CLASSIFIER_IMPORTED and classify_fk_comparison_notes is not None:
            orm_fks = (t.get("orm") or {}).get("foreign_keys") or []
            db_fks = (t.get("db") or {}).get("foreign_keys") or []
            try:
                computed = classify_fk_comparison_notes(
                    orm_fks, db_fks, internal_table_names=internal_tables
                )
                computed = replace_mem_addrs(computed)
                # true note-level counts
                note_kinds: dict[str, int] = {}
                for n in computed or []:
                    k = str((n or {}).get("kind", "UNKNOWN"))
                    note_kinds[k] = note_kinds.get(k, 0) + 1
                diffs["fk_classifier"] = {
                    "used": True,
                    "computed_notes_total": len(computed or []),
                    "computed_note_kinds": dict(sorted(note_kinds.items())),
                    "per_table_distinct_kind_presence": sorted(note_kinds.keys()),
                    "computed_notes": computed or [],
                }
            except Exception:
                diffs["fk_classifier"] = {
                    "used": False,
                    "computed_notes_total": 0,
                    "computed_note_kinds": {},
                    "per_table_distinct_kind_presence": [],
                    "computed_notes": [],
                }
        else:
            diffs["fk_classifier"] = {
                "used": False,
                "computed_notes_total": 0,
                "computed_note_kinds": {},
                "per_table_distinct_kind_presence": [],
                "computed_notes": [],
            }
        for k in [
            "missing_orm_columns_in_db",
            "db_only_columns",
            "type_mismatches",
            "nullability_mismatches",
            "default_mismatches",
            "orm_fk_unresolved",
            "fk_classification_notes",
            "unique_orm_only",
            "unique_db_only",
            "check_orm_only",
            "check_db_only",
        ]:
            if k in diffs and isinstance(diffs[k], list):
                with contextlib.suppress(Exception):
                    diffs[k] = sorted(
                        diffs[k], key=lambda x: json.dumps(x, sort_keys=True, default=str)
                    )
        t["diffs"] = diffs
    data2["tables"] = tables
    data2["_fk_classifier_imported"] = _FK_CLASSIFIER_IMPORTED
    return data2


def aggregate_runtime_counts(norm_report: dict[str, Any]) -> dict[str, Any]:
    tables = norm_report.get("tables") or []
    status_counts: dict[str, int] = {}
    missing_orm_total = 0
    db_only_total = 0
    type_total = 0
    null_total = 0
    default_total = 0
    pk_mismatch_tables: list[str] = []
    orm_fk_unresolved_total = 0
    db_fk_unresolved_total = 0
    fk_note_kinds: dict[str, int] = {}
    fk_classifier_computed_kinds: dict[str, int] = {}
    fk_classifier_used_count = 0
    fk_classifier_computed_total = 0
    fk_classifier_per_table_presence: dict[str, int] = {}
    index_count_mismatch_tables: list[str] = []
    unique_diff_tables: list[str] = []
    check_diff_tables: list[str] = []

    for t in tables:
        tname = t.get("table")
        st = t.get("status") or "UNKNOWN"
        status_counts[st] = status_counts.get(st, 0) + 1
        diffs = t.get("diffs") or {}
        missing_orm_total += len(diffs.get("missing_orm_columns_in_db") or [])
        db_only_total += len(diffs.get("db_only_columns") or [])
        type_total += len(diffs.get("type_mismatches") or [])
        null_total += len(diffs.get("nullability_mismatches") or [])
        default_total += len(diffs.get("default_mismatches") or [])
        if diffs.get("pk_match") is False:
            pk_mismatch_tables.append(tname)
        orm_fk_unresolved_total += int(diffs.get("orm_fk_unresolved_count") or 0)
        db_fk_unresolved_total += int(diffs.get("db_fk_unresolved_count") or 0)
        for note in diffs.get("fk_classification_notes") or []:
            kind = note.get("kind") or "UNKNOWN"
            fk_note_kinds[kind] = fk_note_kinds.get(kind, 0) + 1
        fkc = diffs.get("fk_classifier") or {}
        if fkc.get("used"):
            fk_classifier_used_count += 1
        fk_classifier_computed_total += int(fkc.get("computed_notes_total") or 0)
        for kind, cnt in (fkc.get("computed_note_kinds") or {}).items():
            fk_classifier_computed_kinds[kind] = fk_classifier_computed_kinds.get(kind, 0) + int(
                cnt
            )
        for kind in fkc.get("per_table_distinct_kind_presence") or []:
            fk_classifier_per_table_presence[kind] = (
                fk_classifier_per_table_presence.get(kind, 0) + 1
            )
        ic = diffs.get("index_counts") or {}
        orm_ic = ic.get("orm")
        db_ic = ic.get("db")
        if orm_ic is not None and db_ic is not None and int(orm_ic) != int(db_ic):
            index_count_mismatch_tables.append(tname)
        if diffs.get("unique_constraint_diff"):
            unique_diff_tables.append(tname)
        if diffs.get("check_constraint_diff"):
            check_diff_tables.append(tname)

    pk_mismatch_tables = sorted(pk_mismatch_tables)
    index_count_mismatch_tables = sorted(index_count_mismatch_tables)
    unique_diff_tables = sorted(unique_diff_tables)
    check_diff_tables = sorted(check_diff_tables)

    return {
        "status_counts": dict(sorted(status_counts.items())),
        "tables_total": len(tables),
        "missing_orm_columns_total": missing_orm_total,
        "db_only_columns_total": db_only_total,
        "type_mismatches_total": type_total,
        "nullability_mismatches_total": null_total,
        "default_mismatches_total": default_total,
        "pk_mismatch_tables": pk_mismatch_tables,
        "orm_fk_unresolved_total": orm_fk_unresolved_total,
        "db_fk_unresolved_total": db_fk_unresolved_total,
        "fk_note_kinds": dict(sorted(fk_note_kinds.items())),
        "fk_classifier": {
            "imported": bool(norm_report.get("_fk_classifier_imported")),
            "tables_with_classifier_used": fk_classifier_used_count,
            "computed_notes_total": fk_classifier_computed_total,
            "computed_note_kinds": dict(sorted(fk_classifier_computed_kinds.items())),
            "per_table_distinct_kind_presence_counts": dict(
                sorted(fk_classifier_per_table_presence.items())
            ),
        },
        "index_count_mismatch_tables": index_count_mismatch_tables,
        "unique_constraint_diff_tables": unique_diff_tables,
        "check_constraint_diff_tables": check_diff_tables,
    }


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_classifications(
    runtime_agg: dict[str, Any], runtime_raw: dict[str, Any] | None
) -> dict[str, Any]:
    # Classify discrepancy groups per instructions (counts derived from runtime_agg)
    groups: dict[str, Any] = {}
    tcount = runtime_agg.get("tables_total")
    type_n = runtime_agg.get("type_mismatches_total")
    def_n = runtime_agg.get("default_mismatches_total")
    null_n = runtime_agg.get("nullability_mismatches_total")
    orm_fk_unres = runtime_agg.get("orm_fk_unresolved_total")
    fk_kinds = runtime_agg.get("fk_note_kinds") or {}
    miss_db_fk = fk_kinds.get("MISSING_DATABASE_FK")
    unres_ext_fk = fk_kinds.get("UNRESOLVED_EXTERNAL_FK")
    idx_n = len(runtime_agg.get("index_count_mismatch_tables") or [])
    uniq_n = len(runtime_agg.get("unique_constraint_diff_tables") or [])
    chk_n = len(runtime_agg.get("check_constraint_diff_tables") or [])
    pk_list = runtime_agg.get("pk_mismatch_tables") or []
    groups["runtime_schema_diffs_overall"] = {
        "classification": "Unresolved",
        "rationale": (
            f"Counts are reproduced from authoritative RUNTIME_DISPOSABLE_PG16 parity report evidence "
            f"(tables_total={tcount}). Group-level disposition (defect vs intentional vs legacy) requires "
            "schema/intent review not proven by report alone. Labeled Unresolved unless explicit "
            "intent/legacy proof exists in sources."
        ),
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["type_mismatches"] = {
        "classification": "Unresolved",
        "rationale": f"{type_n} type mismatches observed in runtime disposable PG16 snapshot (derived from runtime_agg); not proven intentional without model/DB design authority.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["default_mismatches"] = {
        "classification": "Unresolved",
        "rationale": f"{def_n} default mismatches observed (derived from runtime_agg); may include legacy/server-default semantics. No explicit legacy/intent proof in analyzed artifacts here.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["nullability_mismatches"] = {
        "classification": "Unresolved",
        "rationale": f"{null_n} nullability mismatches observed in runtime snapshot (derived from runtime_agg); requires domain/contract review.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["fk_notes_unresolved_external"] = {
        "classification": "Unresolved",
        "rationale": f"orm_fk_unresolved_total={orm_fk_unres} with fk note kinds including UNRESOLVED_EXTERNAL_FK={unres_ext_fk}; unresolved external references require owner clarification (derived from runtime_agg).",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["fk_notes_missing_database_fk"] = {
        "classification": "Unresolved",
        "rationale": f"MISSING_DATABASE_FK={miss_db_fk} observed in runtime notes (derived from runtime_agg); could be defect or intentional omission, not proven here.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["index_count_mismatches"] = {
        "classification": "Unresolved",
        "rationale": f"{idx_n} tables show index-count mismatches in runtime snapshot (derived from runtime_agg); needs migration/model intent review.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["unique_constraint_diffs"] = {
        "classification": "Unresolved",
        "rationale": f"{uniq_n} tables show unique-constraint diffs in runtime snapshot (derived from runtime_agg); needs intent review.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    groups["check_constraint_diffs"] = {
        "classification": "Unresolved",
        "rationale": f"{chk_n} tables show check-constraint diffs (derived from runtime_agg); needs intent/defect review.",
        "sources": ["RUNTIME_DISPOSABLE_PG16"],
    }
    if len(pk_list) == 0:
        groups["pk_mismatches"] = {
            "classification": "Unresolved",
            "rationale": (
                "Runtime disposable PG16 reports pk_mismatch_tables empty (0, derived from runtime_agg). "
                "No PK mismatch detected in authoritative runtime snapshot; disposition remains review context (not flagged as defect by runtime)."
            ),
            "sources": ["RUNTIME_DISPOSABLE_PG16"],
        }
    else:
        groups["pk_mismatches"] = {
            "classification": "Unresolved",
            "rationale": f"pk_mismatch_tables={pk_list} (derived from runtime_agg); requires review.",
            "sources": ["RUNTIME_DISPOSABLE_PG16"],
        }
    return groups


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Wave 04 D offline parity disposition analyzer")
    ap.add_argument(
        "--runtime-report",
        required=True,
        help="Path to authoritative runtime SCHEMA_PARITY_REPORT.json",
    )
    ap.add_argument(
        "--static-baseline-doc",
        required=True,
        help="Path to DB_DRIFT_FORENSIC_REPORT.md (static baseline context)",
    )
    ap.add_argument(
        "--heuristic-report",
        required=True,
        help="Path to DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json",
    )
    ap.add_argument("--repo", required=True, help="Repo root path")
    ap.add_argument(
        "--out-dir", required=True, help="Output directory (e.g. /tmp/opencode/wave04_d)"
    )
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve()
    runtime_path = Path(args.runtime_report).resolve()
    static_path = Path(args.static_baseline_doc).resolve()
    heuristic_path = Path(args.heuristic_report).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load
    runtime_raw = None
    heuristic_raw = None
    static_exists = static_path.exists()
    static_sha = sha256_file(static_path) if static_exists else None

    runtime_exists = runtime_path.exists()
    runtime_sha = sha256_file(runtime_path) if runtime_exists else None

    heuristic_exists = heuristic_path.exists()
    heuristic_sha = sha256_file(heuristic_path) if heuristic_exists else None

    report_checks: dict[str, Any] = {}

    if not runtime_exists:
        return 2
    runtime_raw = load_json(runtime_path)
    runtime_kind = detect_report_kind(runtime_path, runtime_raw)
    report_checks["runtime_report"] = runtime_kind

    if runtime_kind.get("stale") or runtime_kind.get("kind") != "PARITY_REPORT_RUNTIME_LIKE":
        # Still allow analysis but must label clearly
        pass

    # normalize runtime if possible
    runtime_norm = None
    runtime_agg = None
    if isinstance(runtime_raw, dict) and "tables" in runtime_raw:
        runtime_norm = normalize_runtime_report(json.loads(json.dumps(runtime_raw)))  # deep copy
        runtime_agg = aggregate_runtime_counts(runtime_norm)
    else:
        return 2
    # heuristic
    heuristic_kind = {"kind": "NOT_LOADED", "stale": False}
    if heuristic_exists:
        heuristic_raw = load_json(heuristic_path)
        heuristic_kind = detect_report_kind(heuristic_path, heuristic_raw)
    report_checks["heuristic_report"] = {
        **heuristic_kind,
        "path": str(heuristic_path),
        "exists": heuristic_exists,
    }
    if heuristic_exists and heuristic_kind.get("kind") != "HEURISTIC_CLASSIFICATION_JSON":
        report_checks["heuristic_report"]["note"] = (
            report_checks["heuristic_report"].get("note") or ""
        ) + " (unexpected shape)"

    # stale/incomplete local copy check (repo docs copy)
    repo_stale_path = repo / "docs" / "pharmacy-platform" / "SCHEMA_PARITY_REPORT.json"
    repo_stale_data = None
    repo_stale_kind = {"kind": "NOT_LOADED", "stale": False}
    if repo_stale_path.exists():
        try:
            repo_stale_data = load_json(repo_stale_path)
            repo_stale_kind = detect_report_kind(repo_stale_path, repo_stale_data)
        except Exception as e:
            repo_stale_kind = {"kind": "LOAD_ERROR", "stale": True, "reasons": [str(e)[:200]]}
    report_checks["repo_stale_copy"] = {
        **repo_stale_kind,
        "path": str(repo_stale_path),
        "exists": repo_stale_path.exists(),
    }

    # Build classifications
    classifications = build_classifications(runtime_agg, runtime_norm)

    # Migration graph facts: derive repo-side counts by read-only scan of versions dir; other notes labeled as externally supplied
    versions_dir = repo / "backend" / "migrations" / "versions"
    revisions_total = None
    try:
        if versions_dir.exists():
            revisions_total = len([p for p in versions_dir.glob("*.py") if p.name != "__init__.py"])
    except Exception:
        revisions_total = None
    migration_graph_facts = {
        "head_repo": "7f87ba2bd419ee63f26aa01502ea6c9525bc026b",
        "alembic_graph_repo_derived": {
            "revisions_total_scanned": revisions_total,
            "scan_path": str(versions_dir),
            "note": "Count derived by listing *.py files in versions dir (read-only). Head/root/merge/depends_on details below are externally supplied facts unless verified separately.",
        },
        "alembic_graph_externally_supplied": {
            "revisions_total_claimed": 101,
            "one_head": "20260908_0001",
            "one_root": "20250322_0000",
            "merges": 4,
            "depends_on": 0,
        },
        "worktree_graph_note": "Worktree has 111 revisions, one head 20261119_0003, 1 root, 4 merges, 0 depends_on (per provided facts; externally supplied).",
        "no_duplicates": True,
        "key_edges": {
            "20260819_0001_parents": ["20260815_0023", "507ea11c820a"],
            "20260908_0001_parents": ["20260819_0004", "20260820_0005", "20260908_0002"],
        },
        "committed_0023_state": (
            "Committed 20260815_0023 fails fresh PG16 with DatatypeMismatch on "
            "pharmacy_drug_substitution_rules_original_drug_catalog_id_fkey (per provided facts). "
            "Dirty working-tree repair passes disposable PG16 but remains NOT_VERIFIED for operational legacy integer IDs."
        ),
        "label": "Mixed: revisions_total_scanned derived read-only from repo versions dir; other graph/head/merge facts are externally supplied in this analysis context.",
    }

    # Reproduce exact runtime counts check: compare against provided parity_summary.json expectations if desired,
    # but we computed from runtime report; record both.
    provided_expected = {
        "source": str(
            Path(tempfile.gettempdir()) / "opencode" / "wave03_db" / "parity_summary.json"
        )
        + " (authoritative context)",
        "tables_all_diff": 27,
        "missing_orm_columns": 216,
        "db_only_columns": 218,
        "type_mismatches": 88,
        "nullability_mismatches": 13,
        "default_mismatches": 116,
        "pk_mismatch": 0,
        "orm_fk_unresolved": 8,
        "db_fk_unresolved": 0,
        "fk_note_kinds": {"MISSING_DATABASE_FK": 16, "UNRESOLVED_EXTERNAL_FK": 8},
        "index_count_mismatch_tables": 22,
        "unique_constraint_diff_tables": 23,
        "check_constraint_diff_tables": 4,
        "check_diff_tables_list": [
            "pharmacy_drug_substitution_requests",
            "pharmacy_drug_substitution_rules",
            "pharmacy_sale_lines",
            "pharmacy_sales",
        ],
    }

    fk_cls = runtime_agg.get("fk_classifier") or {}
    stored_kinds = dict(runtime_agg.get("fk_note_kinds") or {})
    computed_kinds = dict(fk_cls.get("computed_note_kinds") or {})
    stored_sum = sum(stored_kinds.values())
    computed_sum = sum(computed_kinds.values())
    fk_consistency = {
        "note_level_comparison": "exact_equality_required",
        "stored_fk_note_kinds": stored_kinds,
        "stored_fk_note_kinds_sum": stored_sum,
        "classifier_computed_note_kinds": computed_kinds,
        "classifier_computed_notes_total": computed_sum,
        "kinds_equal": stored_kinds == computed_kinds,
        "totals_equal": stored_sum == computed_sum,
        "classifier_imported": fk_cls.get("imported", False),
        "per_table_distinct_kind_presence_counts": fk_cls.get(
            "per_table_distinct_kind_presence_counts", {}
        ),
        "note": (
            "computed_note_kinds/computed_notes_total are note-level counts from scripts.parity_audit_core.classify_fk_comparison_notes "
            "applied per table (same aggregation level as stored fk_note_kinds). per_table_distinct_kind_presence_counts is a separate "
            "count of tables where each kind appeared at least once (not a note count)."
        ),
    }
    per_table_fk = []
    for t in runtime_norm.get("tables") or []:
        fkc = (t.get("diffs") or {}).get("fk_classifier") or {}
        per_table_fk.append({"table": t.get("table"), "fk_classifier": fkc})
    disposition = {
        "generated_utc": datetime.now(UTC).isoformat(),
        "absolute_constraints_acknowledged": [
            "No DB/schema/migration changes performed by this analyzer.",
            "No connection to DB or Alembic execution performed.",
            "No edits to protected files.",
            "All outputs written under requested out-dir only.",
        ],
        "fk_classifier_runtime": fk_cls,
        "fk_classifier_consistency": fk_consistency,
        "per_table_fk_classifier": per_table_fk,
        "sources": {
            "runtime_report": {
                "path": str(runtime_path),
                "sha256": runtime_sha,
                "label": "RUNTIME_DISPOSABLE_PG16",
            },
            "static_baseline_doc": {
                "path": str(static_path),
                "sha256": static_sha,
                "exists": static_exists,
                "label": "STATIC_SOURCE_BASELINE",
                "note": "Prior static baseline counts (e.g. 104 type / 35 FK / 33 default) are different method/snapshot; do not merge with runtime counts.",
            },
            "heuristic_report": {
                "path": str(heuristic_path),
                "sha256": heuristic_sha,
                "exists": heuristic_exists,
                "label": "HEURISTIC_CLASSIFICATION",
                "note": "DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json is heuristic per-table classification, not per-column authority.",
            },
            "repo_stale_copy": report_checks.get("repo_stale_copy"),
        },
        "report_detection": report_checks,
        "migration_graph_facts": migration_graph_facts,
        "runtime_counts_reproduced_from_authoritative_report": runtime_agg,
        "provided_expected_counts_context": provided_expected,
        "counts_match_provided_context": {
            "tables_all_diff_27": (
                runtime_agg.get("tables_total") == 27
                and runtime_agg.get("status_counts") == {"DIFF": 27}
            ),
            "missing_orm_columns_216": runtime_agg.get("missing_orm_columns_total") == 216,
            "db_only_columns_218": runtime_agg.get("db_only_columns_total") == 218,
            "type_mismatches_88": runtime_agg.get("type_mismatches_total") == 88,
            "nullability_mismatches_13": runtime_agg.get("nullability_mismatches_total") == 13,
            "default_mismatches_116": runtime_agg.get("default_mismatches_total") == 116,
            "pk_mismatch_0": len(runtime_agg.get("pk_mismatch_tables") or []) == 0,
            "orm_fk_unresolved_8": runtime_agg.get("orm_fk_unresolved_total") == 8,
            "db_fk_unresolved_0": runtime_agg.get("db_fk_unresolved_total") == 0,
            "fk_note_kinds_match": runtime_agg.get("fk_note_kinds")
            == {"MISSING_DATABASE_FK": 16, "UNRESOLVED_EXTERNAL_FK": 8},
            "index_count_mismatch_tables_22": len(
                runtime_agg.get("index_count_mismatch_tables") or []
            )
            == 22,
            "unique_constraint_diff_tables_23": len(
                runtime_agg.get("unique_constraint_diff_tables") or []
            )
            == 23,
            "check_constraint_diff_tables_4": len(
                runtime_agg.get("check_constraint_diff_tables") or []
            )
            == 4,
        },
        "classifications": classifications,
        "hold_and_gate_status": {
            "HOLD": True,
            "gate_awarded": False,
            "production_claim": False,
            "notes": (
                "No gate awarded. No production claim. Analysis is offline and evidence-bound; "
                "dispositions are conservative (mostly Unresolved) unless proven."
            ),
        },
        "explicit_non_actions": [
            "No migration/schema/DDL/DB changes made.",
            "No dirty historical migration rewritten.",
            "No protected files touched.",
        ],
    }
    # Write disposition.json
    out_json = out_dir / "disposition.json"
    out_md = out_dir / "disposition.md"
    out_json.write_text(json.dumps(disposition, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    # Write markdown
    lines: list[str] = []
    lines.append("# Wave 04 D — Schema Parity Disposition (Offline Analyzer Output)")
    lines.append("")
    lines.append(f"- Generated (UTC): `{disposition['generated_utc']}`")
    lines.append(
        "- Method: offline analysis only (no DB, no Alembic, no network). Uses `scripts.parity_audit_core.classify_fk_comparison_notes` (imported via repo-root `sys.path` adjustment) for FK classification assistance; no DB/network/Alembic calls. Runtime report default memory-address reprs normalized to `<MEMADDR>` in analysis artifacts (counts unaffected)."
    )
    lines.append(
        f"- FK classifier imported at runtime (from disposition): `{fk_cls.get('imported')}`"
    )
    lines.append("")
    lines.append("## Sources (labeled; never collapse conflicting counts)")
    lines.append("")
    lines.append(f"- RUNTIME_DISPOSABLE_PG16: `{runtime_path}` (sha256: `{runtime_sha}`)")
    lines.append(
        f"- STATIC_SOURCE_BASELINE: `{static_path}` (exists={static_exists}, sha256={static_sha})"
    )
    lines.append(
        f"- HEURISTIC_CLASSIFICATION: `{heuristic_path}` (exists={heuristic_exists}, sha256={heuristic_sha})"
    )
    lines.append(
        f"- Repo stale/incomplete copy detected: `{report_checks.get('repo_stale_copy', {}).get('path')}` kind={report_checks.get('repo_stale_copy', {}).get('kind')} stale={report_checks.get('repo_stale_copy', {}).get('stale')}"
    )
    lines.append("")
    lines.append("## Report detection")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(report_checks, indent=2))
    lines.append("```")
    lines.append("")
    lines.append("## Reproduced runtime counts (from authoritative runtime report)")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(runtime_agg, indent=2))
    lines.append("```")
    lines.append("")
    lines.append("## FK classifier (runtime, derived)")
    lines.append("")
    lines.append("```json")
    lines.append(
        json.dumps(
            {"fk_classifier_runtime": fk_cls, "fk_classifier_consistency": fk_consistency}, indent=2
        )
    )
    lines.append("```")
    lines.append("")
    lines.append("## Per-table FK classifier details (from runtime_norm)")
    lines.append("")
    for t in runtime_norm.get("tables") or []:
        fkc = (t.get("diffs") or {}).get("fk_classifier") or {}
        lines.append(f"### {t.get('table')}")
        lines.append("```json")
        lines.append(json.dumps(fkc, indent=2))
        lines.append("```")
        lines.append("")
    lines.append("## Provided context (parity_summary.json) match checks")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(disposition["counts_match_provided_context"], indent=2))
    lines.append("```")
    lines.append("")
    lines.append("## Migration graph facts (from provided evidence)")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(migration_graph_facts, indent=2))
    lines.append("```")
    lines.append("")
    lines.append("## Disposition classifications (exact groups)")
    lines.append("")
    for k, v in classifications.items():
        lines.append(f"### {k}")
        lines.append(f"- Classification: **{v['classification']}**")
        lines.append(f"- Rationale: {v['rationale']}")
        lines.append(f"- Sources: {', '.join(v.get('sources', []))}")
        lines.append("")
    lines.append("## HOLD / gate / production claim")
    lines.append("")
    lines.append(f"- HOLD: **{disposition['hold_and_gate_status']['HOLD']}**")
    lines.append(f"- gate_awarded: **{disposition['hold_and_gate_status']['gate_awarded']}**")
    lines.append(
        f"- production_claim: **{disposition['hold_and_gate_status']['production_claim']}**"
    )
    lines.append(f"- Notes: {disposition['hold_and_gate_status']['notes']}")
    lines.append("")
    lines.append("## Explicit non-actions")
    lines.append("")
    for x in disposition["explicit_non_actions"]:
        lines.append(f"- {x}")
    lines.append("")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
