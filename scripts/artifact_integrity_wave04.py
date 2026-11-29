#!/usr/bin/env python3
"""Generate isolated dependency-evidence integrity artifacts for Wave 04 E.

The repository is read-only here. Git commands are executed for observation,
and the generated checksum manifest is checked locally. The predicate is a
custom evidence label; it is not an attestation or a gate award.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PREDICATE = "urn:gula:dependency-evidence:wave04:v1"
PREDICATE_LANGUAGE = (
    "isolated dependency-evidence snapshot; not closure; not SLSA; not a dependency SBOM"
)
WAVE03_EXPORT_HEAD = "ff194e057e1a63d803ee36fc155b1c4d99912d2b"
DEFAULT_REPO = Path("/home/samertts/workspace/projects/gula-integration")
DEFAULT_WAVE03 = Path(tempfile.gettempdir()) / "opencode" / "wave03_deps"
DEFAULT_OUT_DIR = Path(tempfile.gettempdir()) / "opencode" / "wave04_e"
MANIFEST_NAME = "SHA256SUMS_wave04_e.txt"
CHECK_LOG_NAME = "sha256sum_check_wave04_e.txt"
GENERATED_FILES = (
    "provenance_wave04_e.json",
    "provenance_wave04_e.tsv",
    "integrity_report.md",
)

PROTECTED_PATHS: tuple[str, ...] = (
    ".github/dependabot.yml",
    "backend/pyproject.toml",
    "backend/requirements.txt",
    "backend/requirements-lock.txt",
    "backend/uv.lock",
    "frontend-v3/package.json",
    "frontend-v3/package-lock.json",
    "pyproject.toml",
    "shared/pyproject.toml",
)

RESIDUALS: tuple[str, ...] = (
    "GitHub reachability remains disabled; any runtime or production "
    "relevance is inferred and unverified.",
    "Trivy and Grype databases were absent in Wave 03 evidence; no fresh "
    "vulnerability scan was run and no current finding is claimed.",
    "security-audit scan artifacts are stale and are not treated as current findings.",
    "No alert was dismissed, assigned, or modified.",
    "No gate, certification, or production_ready status was awarded.",
)


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""

    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    """Hash a file without modifying it."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mtime_utc(path: Path) -> str:
    """Return a file modification timestamp in UTC."""

    return datetime.fromtimestamp(path.stat().st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_call(repo: Path, args: list[str]) -> dict[str, Any]:
    """Run one read-only git observation."""

    command = ["git", *args]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, check=False)
    return {
        "command": " ".join(command),
        "exit": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def git_snapshot(repo: Path) -> dict[str, Any]:
    """Capture point-in-time git metadata and status counts."""

    head = git_call(repo, ["rev-parse", "HEAD"])
    branch = git_call(repo, ["branch", "--show-current"])
    upstream = git_call(
        repo,
        ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
    )
    if upstream["exit"] == 0:
        divergence = git_call(repo, ["rev-list", "--left-right", "--count", "HEAD...@{upstream}"])
    else:
        divergence = {
            "command": "git rev-list --left-right --count HEAD...@{upstream}",
            "exit": upstream["exit"],
            "stdout": "NOT_AVAILABLE",
            "stderr": upstream["stderr"],
        }
    status = git_call(repo, ["status", "--porcelain=v1", "--untracked-files=all"])
    lines = status["stdout"].splitlines() if status["stdout"] else []
    counts = Counter(line[:2] for line in lines)
    head_sha = head["stdout"] if head["exit"] == 0 else "UNKNOWN"
    return {
        "head": head_sha,
        "head_matches_wave03_export": head_sha == WAVE03_EXPORT_HEAD,
        "wave03_export_head": WAVE03_EXPORT_HEAD,
        "branch": branch["stdout"] if branch["exit"] == 0 else "UNKNOWN",
        "upstream": upstream["stdout"] if upstream["exit"] == 0 else "UNKNOWN",
        "upstream_divergence": divergence,
        "status_total": len(lines),
        "status_counts": dict(sorted(counts.items())),
        "status_command": status["command"],
        "status_exit": status["exit"],
        "observations": {
            "head": head,
            "branch": branch,
            "upstream": upstream,
            "divergence": divergence,
        },
    }


def protected_snapshot(repo: Path) -> list[dict[str, str]]:
    """Record hashes and git status for protected paths."""

    rows: list[dict[str, str]] = []
    for rel in PROTECTED_PATHS:
        path = repo / rel
        if path.is_file():
            status = git_call(repo, ["status", "--porcelain=v1", "--", rel])["stdout"] or "CLEAN"
        else:
            status = "MISSING"
        rows.append(
            {
                "path": rel,
                "sha256": sha256_file(path) if path.is_file() else "MISSING",
                "bytes": str(path.stat().st_size) if path.is_file() else "0",
                "mtime_utc": mtime_utc(path) if path.is_file() else "",
                "git_status": status,
            }
        )
    return rows


def wave03_snapshot(base: Path) -> list[dict[str, str]]:
    """Hash every Wave 03 evidence file that exists on this host."""

    rows: list[dict[str, str]] = []
    if not base.is_dir():
        return rows
    for path in sorted(base.iterdir(), key=lambda item: item.name):
        if not path.is_file():
            continue
        rows.append(
            {
                "path": str(path),
                "sha256": sha256_file(path),
                "bytes": str(path.stat().st_size),
                "mtime_utc": mtime_utc(path),
            }
        )
    return rows


def sbom_snapshot(sbom: Path | None, label: str) -> dict[str, Any] | None:
    """Record an optional supplied SBOM hash and provenance label."""

    if sbom is None:
        return None
    if not sbom.is_file():
        return {
            "path": str(sbom),
            "label": label,
            "sha256": "MISSING",
            "bytes": "0",
            "mtime_utc": "",
        }
    return {
        "path": str(sbom),
        "label": label,
        "sha256": sha256_file(sbom),
        "bytes": str(sbom.stat().st_size),
        "mtime_utc": mtime_utc(sbom),
    }


def verify_manifest(out_dir: Path, attempt: int) -> dict[str, Any]:
    """Check the generated checksum manifest with sha256sum -c."""

    command = ["sha256sum", "-c", MANIFEST_NAME]
    result = subprocess.run(command, cwd=out_dir, capture_output=True, text=True, check=False)
    return {
        "attempt": attempt,
        "command": "sha256sum -c SHA256SUMS_wave04_e.txt",
        "exit": result.returncode,
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def pending_verification() -> dict[str, Any]:
    """Return the initial placeholder for the checksum check."""

    return {
        "attempt": 0,
        "command": "sha256sum -c SHA256SUMS_wave04_e.txt",
        "exit": None,
        "status": "PENDING",
        "stdout": "",
        "stderr": "",
    }


def write_provenance_json(
    out_dir: Path,
    payload: dict[str, Any],
) -> Path:
    """Write the JSON provenance snapshot."""

    path = out_dir / GENERATED_FILES[0]
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def write_provenance_tsv(
    out_dir: Path,
    git_data: dict[str, Any],
    wave_rows: list[dict[str, str]],
    protected_rows: list[dict[str, str]],
    sbom: dict[str, Any] | None,
) -> Path:
    """Write a flat provenance index."""

    path = out_dir / GENERATED_FILES[1]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["category", "path", "sha256", "bytes", "mtime_utc", "git_status"])
        writer.writerow(
            [
                "predicate",
                PREDICATE,
                "",
                "0",
                "",
                PREDICATE_LANGUAGE,
            ]
        )
        writer.writerow(
            [
                "git",
                "HEAD",
                git_data["head"],
                "0",
                "",
                git_data["branch"],
            ]
        )
        writer.writerow(
            [
                "git",
                "@{upstream}",
                git_data["upstream"],
                "0",
                "",
                git_data["upstream_divergence"]["stdout"],
            ]
        )
        for row in wave_rows:
            writer.writerow(
                [
                    "wave03_export",
                    row["path"],
                    row["sha256"],
                    row["bytes"],
                    row["mtime_utc"],
                    "",
                ]
            )
        for row in protected_rows:
            writer.writerow(
                [
                    "protected_path",
                    row["path"],
                    row["sha256"],
                    row["bytes"],
                    row["mtime_utc"],
                    row["git_status"],
                ]
            )
        if sbom is not None:
            writer.writerow(
                [
                    "sbom",
                    sbom["path"],
                    sbom["sha256"],
                    sbom["bytes"],
                    sbom["mtime_utc"],
                    sbom["label"],
                ]
            )
        for name in GENERATED_FILES[:2]:
            generated = out_dir / name
            if generated.exists() and name != path.name:
                writer.writerow(
                    [
                        "generated_artifact",
                        name,
                        sha256_file(generated),
                        str(generated.stat().st_size),
                        mtime_utc(generated),
                        "",
                    ]
                )
    return path


def render_report(
    payload: dict[str, Any],
    json_hash: str,
    tsv_hash: str,
) -> str:
    """Render the reviewer-facing integrity report."""

    git_data = payload["git"]
    verification = payload["checksum_verification"]
    lines: list[str] = []
    lines.append("# Wave 04 Workstream E — Artifact Integrity Evidence — 2026-11-29")
    lines.append("")
    lines.append("**Mission:** `GULA-MASTER-EXECUTION-2026-001`")
    lines.append(f"**Generated:** `{payload['generated_at_utc']}`")
    lines.append(f"**Predicate:** `{payload['predicate']}`")
    lines.append(f"**Predicate language:** {payload['predicate_language']}")
    lines.append("")
    lines.append(
        "This is an isolated dependency-evidence snapshot. It is not closure, "
        "not SLSA, not a dependency SBOM, and awards no gate."
    )
    lines.append("")
    lines.append("## 1. Git snapshot")
    lines.append("")
    lines.append("| Field | Value |")
    lines.append("|---|---|")
    lines.append(f"| HEAD | `{git_data['head']}` |")
    lines.append(f"| Wave 03 export HEAD | `{git_data['wave03_export_head']}` |")
    lines.append(
        f"| HEAD equals Wave 03 export HEAD | `{git_data['head_matches_wave03_export']}` |"
    )
    lines.append(f"| Branch | `{git_data['branch']}` |")
    lines.append(f"| Upstream | `{git_data['upstream']}` |")
    lines.append(
        f"| Upstream divergence (ahead/behind) | `{git_data['upstream_divergence']['stdout']}` |"
    )
    lines.append(f"| Status entries | `{git_data['status_total']}` |")
    lines.append(f"| Status counts | `{json.dumps(git_data['status_counts'], sort_keys=True)}` |")
    lines.append("")
    lines.append(
        "The Wave 03 export is a point-in-time alert snapshot; the live HEAD "
        "and status values above are read separately and are not claimed to "
        "be identical."
    )
    lines.append("")
    lines.append("## 2. Protected paths")
    lines.append("")
    lines.append("| Path | SHA-256 | Bytes | Git status |")
    lines.append("|---|---|---:|---|")
    for row in payload["protected_paths"]:
        lines.append(
            f"| `{row['path']}` | `{row['sha256']}` | {row['bytes']} | `{row['git_status']}` |"
        )
    lines.append("")
    lines.append("These paths were read only. Their pre-existing diffs were preserved.")
    lines.append("")
    lines.append("## 3. Wave 03 evidence files")
    lines.append("")
    lines.append(f"Files hashed: {payload['wave03_file_count']}")
    lines.append("")
    lines.append("| SHA-256 | Path |")
    lines.append("|---|---|")
    for row in payload["wave03_files"]:
        lines.append(f"| `{row['sha256']}` | `{row['path']}` |")
    lines.append("")
    lines.append("## 4. Optional SBOM")
    lines.append("")
    sbom = payload["sbom"]
    if sbom is None:
        lines.append("No SBOM was supplied to this run; no SBOM hash is claimed.")
    else:
        lines.append("| Field | Value |")
        lines.append("|---|---|")
        lines.append(f"| Path | `{sbom['path']}` |")
        lines.append(f"| Label | `{sbom['label']}` |")
        lines.append(f"| SHA-256 | `{sbom['sha256']}` |")
        lines.append(f"| Bytes | {sbom['bytes']} |")
    lines.append("")
    lines.append("## 5. Generated artifact hashes")
    lines.append("")
    lines.append("| Artifact | SHA-256 |")
    lines.append("|---|---|")
    lines.append(f"| `{GENERATED_FILES[0]}` | `{json_hash}` |")
    lines.append(f"| `{GENERATED_FILES[1]}` | `{tsv_hash}` |")
    lines.append(
        f"| `integrity_report.md` | recorded in `{MANIFEST_NAME}` after final generation |"
    )
    lines.append("")
    lines.append("## 6. Checksum check")
    lines.append("")
    lines.append(f"- Command: `{verification['command']}` (cwd: out-dir)")
    lines.append(f"- Exit: `{verification['exit']}`")
    lines.append(f"- Result: `{verification['status']}`")
    lines.append(f"- Attempt: `{verification['attempt']}`")
    lines.append("- Output:")
    lines.append("")
    lines.append("```text")
    lines.append(verification["stdout"] or "(empty)")
    lines.append("```")
    lines.append("")
    lines.append("## 7. Residuals")
    lines.append("")
    for residual in payload["residuals"]:
        lines.append(f"- {residual}")
    lines.append("")
    lines.append("## 8. Disposition")
    lines.append("")
    lines.append(
        "IMPLEMENTED / TESTED / PARTIALLY CHECKED / NO GATE AWARDED: "
        "the snapshot, hashes, and local checksum check are recorded; "
        "no dependency alert state or release decision was changed."
    )
    lines.append("")
    return "\n".join(lines)


def write_manifest(out_dir: Path) -> Path:
    """Write the checksum manifest for generated artifacts only."""

    path = out_dir / MANIFEST_NAME
    lines = []
    for name in GENERATED_FILES:
        artifact = out_dir / name
        lines.append(f"{sha256_file(artifact)}  {name}\n")
    path.write_text("".join(lines), encoding="utf-8")
    return path


def generate_integrity(
    repo: Path,
    wave03: Path,
    sbom: Path | None,
    sbom_label: str,
    out_dir: Path,
) -> dict[str, Any]:
    """Generate all integrity artifacts and return the final snapshot."""

    out_dir.mkdir(parents=True, exist_ok=True)
    git_data = git_snapshot(repo)
    protected_rows = protected_snapshot(repo)
    wave_rows = wave03_snapshot(wave03)
    sbom_data = sbom_snapshot(sbom, sbom_label)
    payload: dict[str, Any] = {
        "artifact_id": "WAVE04-E-ARTIFACT-INTEGRITY-2026-11-29",
        "generated_at_utc": utc_now(),
        "predicate": PREDICATE,
        "predicate_language": PREDICATE_LANGUAGE,
        "scope": "read-only dependency-evidence snapshot",
        "repo": str(repo),
        "wave03_base": str(wave03),
        "git": git_data,
        "protected_paths": protected_rows,
        "wave03_files": wave_rows,
        "wave03_file_count": len(wave_rows),
        "sbom": sbom_data,
        "residuals": list(RESIDUALS),
        "checksum_manifest": MANIFEST_NAME,
        "checksum_verification": pending_verification(),
    }

    verification = pending_verification()
    last_check = verification
    for attempt in (1, 2, 3):
        payload["checksum_verification"] = verification
        json_path = write_provenance_json(out_dir, payload)
        tsv_path = write_provenance_tsv(out_dir, git_data, wave_rows, protected_rows, sbom_data)
        report = render_report(payload, sha256_file(json_path), sha256_file(tsv_path))
        (out_dir / GENERATED_FILES[2]).write_text(report, encoding="utf-8")
        write_manifest(out_dir)
        last_check = verify_manifest(out_dir, attempt)
        if last_check["exit"] == 0 and last_check["status"] == verification["status"]:
            verification = last_check
            break
        verification = last_check

    payload["checksum_verification"] = verification
    json_path = write_provenance_json(out_dir, payload)
    tsv_path = write_provenance_tsv(out_dir, git_data, wave_rows, protected_rows, sbom_data)
    report = render_report(payload, sha256_file(json_path), sha256_file(tsv_path))
    (out_dir / GENERATED_FILES[2]).write_text(report, encoding="utf-8")
    write_manifest(out_dir)
    final_check = verify_manifest(out_dir, 4)
    check_log = {
        "embedded_verification": verification,
        "final_check_after_rewrite": final_check,
        "stable": (final_check["exit"] == 0 and final_check["status"] == verification["status"]),
    }
    (out_dir / CHECK_LOG_NAME).write_text(
        json.dumps(check_log, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    payload["checksum_verification"] = verification
    payload["final_check_after_rewrite"] = final_check
    payload["check_log_path"] = str(out_dir / CHECK_LOG_NAME)
    return payload


def default_sbom_label(sbom: Path | None) -> str:
    """Describe the provenance label of an optionally supplied SBOM."""

    if sbom is None:
        return "NO_SBOM_SUPPLIED"
    if "head-tree" in str(sbom):
        return "HEAD_ONLY_ARCHIVE_SYFT"
    return "POINT_IN_TIME_DIRTY_TREE_EVIDENCE"


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO)
    parser.add_argument("--sbom", type=Path, default=None)
    parser.add_argument("--sbom-label", type=str, default=None)
    parser.add_argument("--wave03", type=Path, default=DEFAULT_WAVE03)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    return parser.parse_args()


def main() -> int:
    """Generate integrity artifacts and print a compact summary."""

    args = parse_args()
    label = args.sbom_label or default_sbom_label(args.sbom)
    payload = generate_integrity(
        repo=args.repo,
        wave03=args.wave03,
        sbom=args.sbom,
        sbom_label=label,
        out_dir=args.out_dir,
    )
    summary = {
        "predicate": payload["predicate"],
        "head": payload["git"]["head"],
        "status_entries": payload["git"]["status_total"],
        "wave03_files_hashed": payload["wave03_file_count"],
        "protected_paths": len(payload["protected_paths"]),
        "sbom_label": (payload["sbom"] or {}).get("label"),
        "checksum_check": payload["checksum_verification"],
        "out_dir": str(args.out_dir),
    }
    sys.stdout.write(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
