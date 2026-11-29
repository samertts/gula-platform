"""Focused tests for the inert Wave 04 dependency upgrade plan generator."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from scripts.dependency_upgrade_plan_wave04 import (
    DEFAULT_ALERTS,
    DEFAULT_MATRIX,
    DEFAULT_REPO,
    PLAN_STATUS,
    PROTECTED_PATHS,
    REACHABILITY,
    UNKNOWN_PATCH,
    build_plan,
    write_outputs,
)

SCRIPT_PATH = Path(__file__).resolve().parents[1] / ("dependency_upgrade_plan_wave04.py")
FORBIDDEN_CLAIM = re.compile(
    r"\b(?:CLOSED|VERIFIED|certified|SLSA|slsa\.dev|production_ready|"
    r"production-ready|closure)\b",
    re.IGNORECASE,
)
NEGATION = re.compile(
    r"\b(?:not|no|never|without|nor)\b|NOT_APPLIED|HOLD=TRUE",
    re.IGNORECASE,
)
EXPECTED_CRITICAL = {
    526,
    606,
    608,
    609,
    610,
    611,
    659,
    668,
    697,
    698,
    713,
    730,
    735,
    744,
    748,
    765,
    770,
    779,
    835,
    839,
}
REQUIRED_HIGH_ALERTS = {
    492,
    527,
    529,
    531,
    592,
    607,
    614,
    638,
    693,
    694,
    837,
    841,
    848,
    855,
    867,
    804,
}


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_no_unnegated_claims(text: str) -> None:
    """Fail on closure-like claims that are not explicitly negated."""

    offenders = [
        line
        for line in text.splitlines()
        if FORBIDDEN_CLAIM.search(line) and not NEGATION.search(line)
    ]
    assert offenders == [], f"unnegated closure-like language: {offenders}"


def make_alert(
    number: int,
    package: str,
    severity: str,
    state: str,
    manifest: str,
    patch: str | None,
) -> dict[str, Any]:
    """Build a minimal but schema-faithful synthetic alert."""

    vulnerability: dict[str, Any] = {
        "package": {"ecosystem": "npm", "name": package},
        "severity": severity,
        "vulnerable_version_range": "< 9.9.9",
    }
    if patch is not None:
        vulnerability["first_patched_version"] = {"identifier": patch}
    return {
        "number": number,
        "state": state,
        "dependency": {
            "package": {"ecosystem": "npm", "name": package},
            "manifest_path": manifest,
            "version_requirement": "1.0.0",
            "scope": "runtime",
            "relationship": "transitive",
        },
        "security_advisory": {
            "ghsa_id": f"GHSA-synthetic-{number}",
            "cve_id": None,
            "summary": f"synthetic {package} advisory",
            "severity": severity,
        },
        "security_vulnerability": vulnerability,
        "reachability": {"verdict": "disabled"},
        "html_url": f"https://example.invalid/alerts/{number}",
    }


def write_synthetic_exports(tmp_path: Path) -> tuple[Path, Path]:
    """Write small fixture exports beneath tmp_path."""

    alerts = [
        make_alert(
            101,
            "shell-quote",
            "critical",
            "open",
            "mobile-expo/package-lock.json",
            "1.11.0",
        ),
        make_alert(
            102,
            "certifi",
            "critical",
            "open",
            "backend/uv.lock",
            None,
        ),
        make_alert(
            103,
            "node-forge",
            "high",
            "open",
            "mobile-expo/package-lock.json",
            None,
        ),
        make_alert(
            104,
            "ignored",
            "critical",
            "fixed",
            "package-lock.json",
            "2.0.0",
        ),
    ]
    alerts_path = tmp_path / "alerts_synthetic.json"
    alerts_path.write_text(json.dumps(alerts), encoding="utf-8")

    header = (
        "number\tpriority\tseverity\tpackage\tecosystem\tinstalled\t"
        "vuln_range\tfirst_patched\trelationship\tscope\tgh_reach\treach\t"
        "component\tmanifest\tfile_state\tbreaking\tghsa\tcve\tcreated\turl\n"
    )
    matrix_rows = [
        "101\tP0\tcritical\tshell-quote\tnpm\t1.0.0\t< 9.9.9\t1.11.0\t"
        "transitive\truntime\tdisabled\tINFERRED\tfixture\t"
        "mobile-expo/package-lock.json\tCLEAN_BUT_UNASSIGNED_BLOCKED\t"
        "PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED\tGHSA-synthetic-101\t\t\t\n",
        "102\tP0\tcritical\tcertifi\tpip\t1.0.0\t< 9.9.9\t\t"
        "direct\truntime\tdisabled\tINFERRED\tfixture\tbackend/uv.lock\t"
        "DIRTY_BLOCKED\tUNKNOWN_RANGE_OR_NONSEMVER_REVIEW\t"
        "GHSA-synthetic-102\t\t\t\n",
        "103\tP1\thigh\tnode-forge\tnpm\t1.0.0\t< 9.9.9\t\t"
        "transitive\truntime\tdisabled\tINFERRED\tfixture\t"
        "mobile-expo/package-lock.json\tCLEAN_BUT_UNASSIGNED_BLOCKED\t"
        "UNKNOWN_NO_ADVISORY_PATCH\tGHSA-synthetic-103\t\t\t\n",
        "104\tP0\tcritical\tignored\tnpm\t1.0.0\t< 9.9.9\t2.0.0\t"
        "direct\truntime\tdisabled\tINFERRED\tfixture\tpackage-lock.json\t"
        "CLEAN_BUT_UNASSIGNED_BLOCKED\tUNKNOWN_RANGE_OR_NONSEMVER_REVIEW\t"
        "GHSA-synthetic-104\t\t\t\n",
    ]
    matrix_path = tmp_path / "matrix_synthetic.tsv"
    matrix_path.write_text(header + "".join(matrix_rows), encoding="utf-8")
    return alerts_path, matrix_path


def test_synthetic_plan_is_inert_and_preserves_protected_files(tmp_path: Path) -> None:
    """Synthetic exports produce an inert plan without touching protected files."""

    alerts_path, matrix_path = write_synthetic_exports(tmp_path)
    before = {rel: sha256(DEFAULT_REPO / rel) for rel in PROTECTED_PATHS}

    plan = build_plan(alerts_path, matrix_path, DEFAULT_REPO)
    out_dir = tmp_path / "synthetic_out"
    paths = write_outputs(plan, out_dir)

    assert plan["counts"]["open_alerts"] == 3
    assert plan["counts"]["critical_rows"] == 2
    assert plan["counts"]["high_priority_rows"] == 1
    assert {row["alert_number"] for row in plan["critical_rows"]} == {101, 102}

    all_rows = plan["critical_rows"] + plan["high_priority_rows"]
    assert all(row["status"] == PLAN_STATUS for row in all_rows)
    assert all(row["reachability"] == REACHABILITY for row in all_rows)
    assert all(
        row["proposed_command_string"].startswith("INERT_TEXT_NOT_EXECUTED:") for row in all_rows
    )

    patched = {row["alert_number"]: row for row in plan["critical_rows"]}
    assert patched[101]["first_patched_version"] == "1.11.0"
    assert patched[102]["first_patched_version"] == UNKNOWN_PATCH
    assert patched[102]["first_patched_version_source"] == "MISSING_IN_WAVE03_EXPORT"
    assert patched[102]["file_state"] == "DIRTY_PROTECTED"
    assert patched[101]["file_state"] == "CLEAN_BUT_UNASSIGNED_BLOCKED"

    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert "HOLD=TRUE" in markdown
    assert "PROPOSED / NOT APPLIED" in markdown
    assert_no_unnegated_claims(markdown)
    assert paths["json"].is_file()

    after = {rel: sha256(DEFAULT_REPO / rel) for rel in PROTECTED_PATHS}
    assert before == after


def test_real_export_has_exact_critical_set_and_high_subset(tmp_path: Path) -> None:
    """The authoritative Wave 03 export yields exactly the mapped 20 rows."""

    assert DEFAULT_ALERTS.is_file()
    assert DEFAULT_MATRIX.is_file()

    plan = build_plan(DEFAULT_ALERTS, DEFAULT_MATRIX, DEFAULT_REPO)
    critical = plan["critical_rows"]
    assert len(critical) == 20
    assert {row["alert_number"] for row in critical} == EXPECTED_CRITICAL
    assert plan["counts"]["open_alerts"] == 381
    assert plan["counts"]["open_by_severity"] == {
        "critical": 20,
        "high": 191,
        "low": 28,
        "medium": 142,
    }

    high_numbers = {row["alert_number"] for row in plan["high_priority_rows"]}
    assert high_numbers >= REQUIRED_HIGH_ALERTS
    assert all(row["severity"] == "high" for row in plan["high_priority_rows"])

    rows = critical + plan["high_priority_rows"]
    assert all(row["status"] == PLAN_STATUS for row in rows)
    assert all(row["reachability"] == REACHABILITY for row in rows)
    assert all(row["source_reachability_verdict"] == "disabled" for row in rows)
    unknown_rows = [row for row in rows if row["first_patched_version"] == UNKNOWN_PATCH]
    assert 607 in {row["alert_number"] for row in unknown_rows}
    assert all(
        row["first_patched_version_source"] == "MISSING_IN_WAVE03_EXPORT" for row in unknown_rows
    )

    paths = write_outputs(plan, tmp_path / "real_out")
    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert "Exact open critical rows (20)" in markdown
    assert "HOLD=TRUE" in markdown
    assert_no_unnegated_claims(markdown)


def test_generator_source_has_no_process_execution_api() -> None:
    """The generator source contains no process-launching API."""

    source = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "os.system" not in source
    assert "import os" not in source
    assert "Popen" not in source
