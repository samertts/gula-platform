"""Tests for parity_disposition_analyzer (offline, no DB/network)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
ANALYZER = REPO_ROOT / "scripts" / "parity_disposition_analyzer.py"

# Protected files list from task
PROTECTED_FILES = [
    REPO_ROOT / "backend" / "migrations" / "versions" / "20260815_0023_drug_substitution.py",
    REPO_ROOT / "backend" / "migrations" / "versions" / "20260716_0003_pharmacy_platform.py",
    REPO_ROOT / "backend" / "tests" / "test_parity_inspector_integration_db.py",
    REPO_ROOT / "backend" / "tests" / "test_parity_audit_subprocess.py",
    REPO_ROOT / "scripts" / "parity_audit_dbdrift002.py",
]

RUNTIME_REPORT = (
    Path(tempfile.gettempdir()) / "opencode" / "wave03_db" / "parity" / "SCHEMA_PARITY_REPORT.json"
)
STATIC_DOC = REPO_ROOT / "docs" / "pharmacy-platform" / "DB_DRIFT_FORENSIC_REPORT.md"
HEURISTIC_REPORT = (
    REPO_ROOT / "docs" / "pharmacy-platform" / "DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json"
)

# The authoritative runtime report is produced by a disposable-database audit
# run and lives outside the repository (the committed
# docs/pharmacy-platform/SCHEMA_PARITY_REPORT.json is the intentionally stale
# copy used for drift detection). The count/format assertions below are tied
# to that exact evidence artifact, so they can only run where it is present.
requires_runtime_report = pytest.mark.skipif(
    not RUNTIME_REPORT.exists(),
    reason=(
        "authoritative runtime schema-parity report is an external evidence "
        "artifact produced by parity_audit_dbdrift002.py; run the audit and "
        "place SCHEMA_PARITY_REPORT.json under the path above to execute"
    ),
)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


@requires_runtime_report
def test_protected_files_hashes_unchanged_before_after(tmp_path: Path) -> None:
    before = {str(p): _sha256(p) for p in PROTECTED_FILES}
    # Run analyzer against real reports into tmp output
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    cmd = [
        sys.executable,
        str(ANALYZER),
        "--runtime-report",
        str(RUNTIME_REPORT),
        "--static-baseline-doc",
        str(STATIC_DOC),
        "--heuristic-report",
        str(HEURISTIC_REPORT),
        "--repo",
        str(REPO_ROOT),
        "--out-dir",
        str(out_dir),
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    after = {str(p): _sha256(p) for p in PROTECTED_FILES}
    assert before == after


@requires_runtime_report
def test_analyzer_reproduces_exact_runtime_counts_and_outputs(tmp_path: Path) -> None:
    out_dir = tmp_path / "out2"
    out_dir.mkdir()
    cmd = [
        sys.executable,
        str(ANALYZER),
        "--runtime-report",
        str(RUNTIME_REPORT),
        "--static-baseline-doc",
        str(STATIC_DOC),
        "--heuristic-report",
        str(HEURISTIC_REPORT),
        "--repo",
        str(REPO_ROOT),
        "--out-dir",
        str(out_dir),
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    jpath = out_dir / "disposition.json"
    mpath = out_dir / "disposition.md"
    assert jpath.exists()
    assert mpath.exists()
    data = json.loads(jpath.read_text(encoding="utf-8"))
    counts = data["runtime_counts_reproduced_from_authoritative_report"]
    assert counts["tables_total"] == 27
    assert counts["status_counts"] == {"DIFF": 27}
    assert counts["missing_orm_columns_total"] == 216
    assert counts["db_only_columns_total"] == 218
    assert counts["type_mismatches_total"] == 88
    assert counts["nullability_mismatches_total"] == 13
    assert counts["default_mismatches_total"] == 116
    assert counts["pk_mismatch_tables"] == []
    assert counts["orm_fk_unresolved_total"] == 8
    assert counts["db_fk_unresolved_total"] == 0
    assert counts["fk_note_kinds"] == {"MISSING_DATABASE_FK": 16, "UNRESOLVED_EXTERNAL_FK": 8}
    assert len(counts["index_count_mismatch_tables"]) == 22
    assert counts["unique_constraint_diff_tables"] == [
        "pharmacy_allergy_rules",
        "pharmacy_clinical_guidelines",
        "pharmacy_contraindication_rules",
        "pharmacy_dispense_queue",
        "pharmacy_dispense_records",
        "pharmacy_dose_guidelines",
        "pharmacy_drug_batches",
        "pharmacy_drug_catalog",
        "pharmacy_drug_interaction_rules",
        "pharmacy_drug_monitoring",
        "pharmacy_drug_returns",
        "pharmacy_drug_suppliers",
        "pharmacy_inventory_forecasts",
        "pharmacy_inventory_transfer_items",
        "pharmacy_inventory_transfers",
        "pharmacy_prescription_items",
        "pharmacy_prescriptions",
        "pharmacy_recalls",
        "pharmacy_stock_levels",
        "pharmacy_stock_movements",
        "pharmacy_stores",
        "pharmacy_warehouses",
        "pharmacy_waste_records",
    ]
    assert counts["check_constraint_diff_tables"] == [
        "pharmacy_drug_substitution_requests",
        "pharmacy_drug_substitution_rules",
        "pharmacy_sale_lines",
        "pharmacy_sales",
    ]


@requires_runtime_report
def test_stale_report_detection(tmp_path: Path) -> None:
    out_dir = tmp_path / "out3"
    out_dir.mkdir()
    cmd = [
        sys.executable,
        str(ANALYZER),
        "--runtime-report",
        str(RUNTIME_REPORT),
        "--static-baseline-doc",
        str(STATIC_DOC),
        "--heuristic-report",
        str(HEURISTIC_REPORT),
        "--repo",
        str(REPO_ROOT),
        "--out-dir",
        str(out_dir),
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    data = json.loads((out_dir / "disposition.json").read_text(encoding="utf-8"))
    repo_stale = data["report_detection"]["repo_stale_copy"]
    assert repo_stale["exists"] is True
    assert repo_stale["stale"] is True
    assert repo_stale["kind"] in (
        "PARITY_REPORT_INCOMPLETE",
        "PARITY_REPORT_STALE_DEFAULT_REPRS",
        "PARITY_REPORT_UNKNOWN_SHAPE",
    )


@requires_runtime_report
def test_no_collapse_of_static_and_runtime_counts(tmp_path: Path) -> None:
    out_dir = tmp_path / "out4"
    out_dir.mkdir()
    cmd = [
        sys.executable,
        str(ANALYZER),
        "--runtime-report",
        str(RUNTIME_REPORT),
        "--static-baseline-doc",
        str(STATIC_DOC),
        "--heuristic-report",
        str(HEURISTIC_REPORT),
        "--repo",
        str(REPO_ROOT),
        "--out-dir",
        str(out_dir),
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    data = json.loads((out_dir / "disposition.json").read_text(encoding="utf-8"))
    assert data["sources"]["runtime_report"]["label"] == "RUNTIME_DISPOSABLE_PG16"
    assert data["sources"]["static_baseline_doc"]["label"] == "STATIC_SOURCE_BASELINE"
    assert data["sources"]["heuristic_report"]["label"] == "HEURISTIC_CLASSIFICATION"
    assert "different method/snapshot" in (data["sources"]["static_baseline_doc"].get("note") or "")


def test_fk_classifier_reuse_and_no_db_network_imports() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("parity_disposition_analyzer_mod", ANALYZER)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert getattr(mod, "_FK_CLASSIFIER_IMPORTED", False) is True
    assert callable(getattr(mod, "classify_fk_comparison_notes", None))
    # Also ensure source has no DB/network/subprocess libs
    src = ANALYZER.read_text(encoding="utf-8")
    forbidden = [
        "import psycopg",
        "from psycopg",
        "import requests",
        "from requests",
        "import httpx",
        "import sqlalchemy",
        "subprocess",
    ]
    for tok in forbidden:
        assert tok not in src, f"forbidden token found in analyzer: {tok}"


@requires_runtime_report
def test_stable_normalization_no_memaddr_tokens_in_written_outputs(tmp_path: Path) -> None:
    out_dir = tmp_path / "out5"
    out_dir.mkdir()
    cmd = [
        sys.executable,
        str(ANALYZER),
        "--runtime-report",
        str(RUNTIME_REPORT),
        "--static-baseline-doc",
        str(STATIC_DOC),
        "--heuristic-report",
        str(HEURISTIC_REPORT),
        "--repo",
        str(REPO_ROOT),
        "--out-dir",
        str(out_dir),
    ]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    jtxt = (out_dir / "disposition.json").read_text(encoding="utf-8")
    import re

    assert re.search(r"0x[0-9a-fA-F]{6,}", jtxt) is None
