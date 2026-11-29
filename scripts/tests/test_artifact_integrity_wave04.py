"""Focused tests for the Wave 04 artifact integrity evidence generator."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from scripts.artifact_integrity_wave04 import (
    DEFAULT_REPO,
    DEFAULT_WAVE03,
    GENERATED_FILES,
    MANIFEST_NAME,
    PREDICATE,
    PREDICATE_LANGUAGE,
    PROTECTED_PATHS,
    generate_integrity,
)

HEAD_SBOM = Path(tempfile.gettempdir()) / "opencode" / "wave04_e" / "head_tree_sbom.cdx.json"
FORBIDDEN_CLAIM = re.compile(
    r"\b(?:CLOSED|VERIFIED|certified|SLSA|slsa\.dev|production_ready|"
    r"production-ready|closure)\b",
    re.IGNORECASE,
)
NEGATION = re.compile(
    r"\b(?:not|no|never|without|nor)\b|NOT_APPLIED|HOLD=TRUE",
    re.IGNORECASE,
)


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


def test_integrity_artifacts_verify_and_preserve_protected_files(
    tmp_path: Path,
) -> None:
    """Generated evidence is complete, self-consistent, and read-only."""

    before = {rel: sha256(DEFAULT_REPO / rel) for rel in PROTECTED_PATHS}
    out_dir = tmp_path / "integrity_out"
    sbom = HEAD_SBOM if HEAD_SBOM.is_file() else None

    payload = generate_integrity(
        repo=DEFAULT_REPO,
        wave03=DEFAULT_WAVE03,
        sbom=sbom,
        sbom_label="HEAD_ONLY_ARCHIVE_SYFT" if sbom else "NO_SBOM_SUPPLIED",
        out_dir=out_dir,
    )

    after = {rel: sha256(DEFAULT_REPO / rel) for rel in PROTECTED_PATHS}
    assert before == after

    for name in (*GENERATED_FILES, MANIFEST_NAME, "sha256sum_check_wave04_e.txt"):
        assert (out_dir / name).is_file(), f"missing generated file: {name}"

    manifest_lines = (out_dir / MANIFEST_NAME).read_text(encoding="utf-8").splitlines()
    manifest_names = [line.split("  ", 1)[1] for line in manifest_lines]
    assert manifest_names == list(GENERATED_FILES)

    check = subprocess.run(
        ["sha256sum", "-c", MANIFEST_NAME],
        cwd=out_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stderr
    assert check.stdout.count(": OK") == len(GENERATED_FILES)
    assert "FAILED" not in check.stdout

    data = json.loads((out_dir / GENERATED_FILES[0]).read_text(encoding="utf-8"))
    assert data["predicate"] == PREDICATE
    assert data["predicate_language"] == PREDICATE_LANGUAGE
    assert "not closure" in data["predicate_language"]
    assert "not SLSA" in data["predicate_language"]
    assert "not a dependency SBOM" in data["predicate_language"]
    assert data["checksum_verification"]["exit"] == 0
    check_log = json.loads((out_dir / "sha256sum_check_wave04_e.txt").read_text(encoding="utf-8"))
    assert check_log["embedded_verification"]["exit"] == 0
    assert check_log["final_check_after_rewrite"]["exit"] == 0
    assert check_log["stable"] is True

    assert data["git"]["head"]
    assert data["git"]["branch"]
    assert "upstream_divergence" in data["git"]
    assert data["git"]["status_total"] > 0
    assert data["git"]["status_counts"]

    assert {row["path"] for row in data["protected_paths"]} >= set(PROTECTED_PATHS)
    assert all(row["sha256"] not in {"", None} for row in data["protected_paths"])
    assert data["wave03_file_count"] > 0
    assert any(row["path"].endswith("alerts_all.json") for row in data["wave03_files"])
    assert any(row["path"].endswith("OPEN_ALERTS_MATRIX.tsv") for row in data["wave03_files"])
    if sbom is not None:
        assert data["sbom"]["sha256"] == sha256(sbom)
    else:
        assert data["sbom"] is None

    tsv = (out_dir / GENERATED_FILES[1]).read_text(encoding="utf-8")
    assert PREDICATE in tsv
    assert "protected_path" in tsv

    report = (out_dir / GENERATED_FILES[2]).read_text(encoding="utf-8")
    assert PREDICATE in report
    assert "not closure" in report
    assert "not SLSA" in report
    assert "not a dependency SBOM" in report
    assert "checksum check" in report.lower()
    assert_no_unnegated_claims(report)


def test_optional_sbom_is_genuinely_optional(tmp_path: Path) -> None:
    """Omitting the SBOM is recorded without weakening other evidence."""

    out_dir = tmp_path / "no_sbom_out"
    payload = generate_integrity(
        repo=DEFAULT_REPO,
        wave03=DEFAULT_WAVE03,
        sbom=None,
        sbom_label="NO_SBOM_SUPPLIED",
        out_dir=out_dir,
    )

    assert payload["sbom"] is None
    check = subprocess.run(
        ["sha256sum", "-c", MANIFEST_NAME],
        cwd=out_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stderr
    assert check.stdout.count(": OK") == len(GENERATED_FILES)

    report = (out_dir / GENERATED_FILES[2]).read_text(encoding="utf-8")
    assert "No SBOM was supplied" in report
    assert_no_unnegated_claims(report)
