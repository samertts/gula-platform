#!/usr/bin/env python3
"""Build a read-only dependency upgrade plan from the Wave 03 exports.

This module reads the authenticated GitHub alert export and the Wave 03 open
alert matrix, then emits inert planning artifacts. It never edits a manifest,
never regenerates a lockfile, and never invokes a package manager or any other
external process API. All proposed commands are text for a human approver.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

WAVE03_EXPORT_HEAD = "ff194e057e1a63d803ee36fc155b1c4d99912d2b"
REACHABILITY = "DISABLED_INFERRED_UNVERIFIED"
PLAN_STATUS = "NOT_APPLIED_PENDING_PATH_LEVEL_APPROVAL"
DIRTY_STATE = "DIRTY_PROTECTED"
CLEAN_BLOCKED_STATE = "CLEAN_BUT_UNASSIGNED_BLOCKED"
UNKNOWN_PATCH = "UNKNOWN"

_TMP_OPENCODE = Path(tempfile.gettempdir()) / "opencode"
DEFAULT_ALERTS = _TMP_OPENCODE / "wave03_deps" / "alerts_all.json"
DEFAULT_MATRIX = _TMP_OPENCODE / "wave03_deps" / "OPEN_ALERTS_MATRIX.tsv"
DEFAULT_REPO = Path("/home/samertts/workspace/projects/gula-integration")
DEFAULT_OUT_DIR = _TMP_OPENCODE / "wave04_e"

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

CLEAN_UNASSIGNED_PATHS: tuple[str, ...] = (
    "mobile-expo/package-lock.json",
    "apps/gula-web-suite/pnpm-lock.yaml",
    "apps/gula-platform-ui-refresh/pnpm-lock.yaml",
    "package-lock.json",
    "pnpm-lock.yaml",
    "contracts/sdk/typescript/package-lock.json",
    "platform/ui/package-lock.json",
    "platform/apps/pharmacy/package-lock.json",
    "mobile/android/settings.gradle.kts",
)

# Domains are planning labels derived from package purpose; they are not
# runtime reachability findings. Every reachability verdict remains disabled.
HIGH_PRIORITY_DOMAINS: dict[str, str] = {
    "joserfc": "auth/jwt",
    "node-forge": "crypto/tls",
    "follow-redirects": "internet-facing http",
    "urllib3": "internet-facing http",
    "pyasn1": "crypto/asn1",
    "dnspython": "internet-facing dns",
    "undici": "internet-facing http",
    "axios": "internet-facing http",
    "body-parser": "api middleware",
    "compression": "api middleware",
    "zod": "api input validation",
    "@xmldom/xmldom": "xml parsing",
    "org.bouncycastle:bcprov-jdk18on": "crypto",
    "com.google.guava:guava": "java libraries",
}

HIGH_PRIORITIES: frozenset[str] = frozenset({"P0", "P1", "P1_REVIEW"})
MAX_HIGH_ROWS_PER_PACKAGE = 2
INERT_PREFIX = "INERT_TEXT_NOT_EXECUTED"


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""

    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    """Hash a file without changing it."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_alerts(path: Path) -> list[dict[str, Any]]:
    """Load the authoritative JSON export."""

    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError(f"expected a list of alerts in {path}")
    return data


def load_matrix(path: Path) -> dict[int, dict[str, str]]:
    """Load the Wave 03 TSV matrix keyed by alert number."""

    rows: dict[int, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            raw_number = row.get("number")
            try:
                number = int(raw_number or "")
            except ValueError:
                continue
            rows[number] = row
    return rows


def alert_number(alert: dict[str, Any]) -> int:
    """Return the numeric GitHub alert identifier."""

    return int(alert["number"])


def alert_severity(alert: dict[str, Any]) -> str:
    """Return advisory severity with a conservative fallback."""

    advisory = alert.get("security_advisory") or {}
    return str(advisory.get("severity") or "UNKNOWN").lower()


def first_patched(alert: dict[str, Any]) -> tuple[str, str]:
    """Return the advisory patch identifier and its provenance.

    A missing identifier is preserved as UNKNOWN; no version is inferred.
    """

    vulnerability = alert.get("security_vulnerability") or {}
    patch = vulnerability.get("first_patched_version") or {}
    identifier = patch.get("identifier")
    if identifier is None or str(identifier).strip() == "":
        return UNKNOWN_PATCH, "MISSING_IN_WAVE03_EXPORT"
    return str(identifier), "WAVE03_EXPORT"


def file_state_for(manifest_path: str) -> str:
    """Classify a path using the explicit ownership boundary."""

    if manifest_path in PROTECTED_PATHS:
        return DIRTY_STATE
    return CLEAN_BLOCKED_STATE


def approval_owner_for(manifest_path: str, domain: str) -> str:
    """Return the named owner(s) who must approve a path-level change."""

    if manifest_path.startswith(("apps/gula-web-suite/", "apps/gula-platform-ui-refresh/")):
        return "Web App Owner + Security Architecture Owner"
    if manifest_path.startswith("mobile-expo/"):
        return "Mobile Expo Owner + Security Architecture Owner"
    if manifest_path.startswith("mobile/android/"):
        return "Android Platform Owner + Security Architecture Owner"
    if manifest_path.startswith("contracts/sdk/"):
        return "SDK Owner + Security Architecture Owner"
    if manifest_path.startswith("frontend-v3/"):
        return "Frontend Platform Owner + Security Architecture Owner"
    if manifest_path.startswith("platform/"):
        return "Platform UI Owner + Security Architecture Owner"
    if manifest_path in {"package-lock.json", "pnpm-lock.yaml"}:
        return "Workspace Tooling Owner + Security Architecture Owner"
    if manifest_path.startswith("backend/") or domain in {
        "internet-facing http",
        "crypto/asn1",
        "internet-facing dns",
        "auth/jwt",
    }:
        return "Backend Platform Owner + Security Architecture Owner"
    if manifest_path.startswith(".github/"):
        return "Dependency Governance Owner + Security Architecture Owner"
    if manifest_path.startswith("shared/"):
        return "Shared Library Owner + Security Architecture Owner"
    return "Repository Owner + Security Architecture Owner"


def proposed_command(row: dict[str, Any]) -> str:
    """Return an inert illustrative command string; never execute it."""

    patch = row["first_patched_version"]
    if patch == UNKNOWN_PATCH:
        return (
            f"{INERT_PREFIX}: no advisory patch is published for "
            f"{row['package']} alert {row['alert_number']}; do not invent a version"
        )

    package = row["package"]
    manifest = row["manifest_path"]
    ecosystem = str(row["ecosystem"]).lower()
    target_dir = str(Path(manifest).parent)
    if ecosystem == "pip":
        return (
            f"{INERT_PREFIX}: cd {target_dir} && uv lock --upgrade-package "
            f"{package.lower()}=={patch} (approval required)"
        )
    if ecosystem == "npm" and manifest.endswith("pnpm-lock.yaml"):
        return (
            f"{INERT_PREFIX}: cd {target_dir} && pnpm install --lockfile-only "
            f"{package}@{patch} (approval required)"
        )
    if ecosystem == "npm":
        return (
            f"{INERT_PREFIX}: cd {target_dir} && npm install --package-lock-only "
            f"{package}@{patch} (approval required)"
        )
    if ecosystem in {"pnpm", "yarn"}:
        return (
            f"{INERT_PREFIX}: cd {target_dir} && pnpm install --lockfile-only "
            f"{package}@{patch} (approval required)"
        )
    if ecosystem == "maven":
        return (
            f"{INERT_PREFIX}: edit Gradle constraint {package}:{patch} in "
            f"{manifest} (approval required)"
        )
    return (
        f"{INERT_PREFIX}: apply advisory floor {package}=={patch} in {manifest} "
        f"with the native resolver (approval required)"
    )


def issue_row(
    alert: dict[str, Any],
    matrix_row: dict[str, str] | None,
    domain: str,
) -> dict[str, Any]:
    """Project one open alert into the planning schema."""

    dependency = alert.get("dependency") or {}
    package_info = dependency.get("package") or {}
    advisory = alert.get("security_advisory") or {}
    manifest_path = str(dependency.get("manifest_path") or "UNKNOWN_MANIFEST")
    patch, patch_source = first_patched(alert)
    row: dict[str, Any] = {
        "alert_number": alert_number(alert),
        "package": str(package_info.get("name") or "UNKNOWN_PACKAGE"),
        "ecosystem": str(package_info.get("ecosystem") or "UNKNOWN"),
        "relationship": dependency.get("relationship"),
        "scope": dependency.get("scope"),
        "installed_version": str(dependency.get("version_requirement") or "UNKNOWN"),
        "first_patched_version": patch,
        "first_patched_version_source": patch_source,
        "ghsa_id": advisory.get("ghsa_id"),
        "cve_id": advisory.get("cve_id"),
        "advisory_summary": advisory.get("summary"),
        "advisory_url": alert.get("html_url") or alert.get("url"),
        "severity": alert_severity(alert),
        "priority": (matrix_row or {}).get("priority", "UNKNOWN"),
        "domain": domain,
        "manifest_path": manifest_path,
        "file_state": file_state_for(manifest_path),
        "reachability": REACHABILITY,
        "source_reachability_verdict": (alert.get("reachability") or {}).get("verdict"),
        "status": PLAN_STATUS,
        "breaking_assessment": (matrix_row or {}).get(
            "breaking", "UNKNOWN_RANGE_OR_NONSEMVER_REVIEW"
        ),
        "proposed_command_string": "",
        "approval_owner": approval_owner_for(manifest_path, domain),
    }
    row["proposed_command_string"] = proposed_command(row)
    return row


def select_critical(
    alerts: list[dict[str, Any]], matrix: dict[int, dict[str, str]]
) -> list[dict[str, Any]]:
    """Return the exact set of open critical alerts."""

    selected = [
        issue_row(alert, matrix.get(alert_number(alert)), "critical")
        for alert in alerts
        if alert.get("state") == "open" and alert_severity(alert) == "critical"
    ]
    return sorted(selected, key=lambda item: item["alert_number"])


def select_high_priority(
    alerts: list[dict[str, Any]], matrix: dict[int, dict[str, str]]
) -> list[dict[str, Any]]:
    """Return a bounded, evidence-backed open high-priority subset."""

    candidates: list[dict[str, Any]] = []
    for alert in alerts:
        number = alert_number(alert)
        if alert.get("state") != "open" or alert_severity(alert) != "high":
            continue
        package = str(((alert.get("dependency") or {}).get("package") or {}).get("name") or "")
        domain = HIGH_PRIORITY_DOMAINS.get(package.lower())
        if domain is None:
            continue
        row_data = matrix.get(number)
        if row_data is not None and row_data.get("priority") not in HIGH_PRIORITIES:
            continue
        candidates.append(issue_row(alert, row_data, domain))

    candidates.sort(key=lambda item: (item["package"].lower(), item["alert_number"]))
    counts: Counter[str] = Counter()
    selected: list[dict[str, Any]] = []
    for row in candidates:
        key = row["package"].lower()
        if counts[key] >= MAX_HIGH_ROWS_PER_PACKAGE:
            continue
        counts[key] += 1
        selected.append(row)
    return selected


def protected_snapshot(repo: Path) -> list[dict[str, str]]:
    """Record point-in-time hashes for protected files without writing them."""

    rows: list[dict[str, str]] = []
    for rel in PROTECTED_PATHS:
        path = repo / rel
        if path.is_file():
            rows.append(
                {
                    "path": rel,
                    "sha256": sha256_file(path),
                    "observed_state": "EXISTS",
                    "planning_file_state": DIRTY_STATE,
                }
            )
        else:
            rows.append(
                {
                    "path": rel,
                    "sha256": "MISSING",
                    "observed_state": "MISSING",
                    "planning_file_state": DIRTY_STATE,
                }
            )
    return rows


def build_plan(alerts_path: Path, matrix_path: Path, repo: Path) -> dict[str, Any]:
    """Assemble the complete inert upgrade plan."""

    alerts = load_alerts(alerts_path)
    matrix = load_matrix(matrix_path)
    critical = select_critical(alerts, matrix)
    high = select_high_priority(alerts, matrix)
    open_alerts = [alert for alert in alerts if alert.get("state") == "open"]
    open_by_severity = Counter(alert_severity(alert) for alert in open_alerts)

    return {
        "plan_id": "WAVE04-E-DEPENDENCY-UPGRADE-PLAN-2026-11-29",
        "generated_at_utc": utc_now(),
        "wave03_export_head": WAVE03_EXPORT_HEAD,
        "current_repo_head_note": (
            "Live HEAD is read by the companion integrity artifact; this plan "
            "uses the Wave 03 export as the authoritative alert snapshot."
        ),
        "hold": True,
        "posture": "PROPOSED / NOT APPLIED",
        "reachability": REACHABILITY,
        "status": PLAN_STATUS,
        "approval_boundary": (
            "No dependency file edit, package-manager execution, alert state "
            "change, or gate award is permitted until written path-level "
            "approval from the named owner(s) reconciles pre-existing dirty "
            "diffs and explicitly grants commit/push authority."
        ),
        "counts": {
            "alerts_in_export": len(alerts),
            "open_alerts": len(open_alerts),
            "open_by_severity": dict(sorted(open_by_severity.items())),
            "critical_rows": len(critical),
            "high_priority_rows": len(high),
            "matrix_rows": len(matrix),
        },
        "evidence": {
            "alerts_path": str(alerts_path),
            "alerts_sha256": sha256_file(alerts_path),
            "matrix_path": str(matrix_path),
            "matrix_sha256": sha256_file(matrix_path),
        },
        "critical_rows": critical,
        "high_priority_rows": high,
        "protected_paths": protected_snapshot(repo),
        "clean_unassigned_paths": list(CLEAN_UNASSIGNED_PATHS),
        "residuals": [
            "GitHub reachability is disabled; runtime or production relevance "
            "is inferred and unverified for every open alert.",
            "Alert 607 has no advisory first-patched version in the export; "
            "the plan keeps UNKNOWN and invents no version.",
            "Trivy and Grype databases were absent in Wave 03 evidence; no "
            "fresh vulnerability scan is claimed here.",
            "security-audit scan artifacts are stale and are not treated as current findings.",
        ],
        "disposition": (
            "IMPLEMENTED / TESTED / PARTIALLY CHECKED / PROPOSED / BLOCKED: "
            "planning code and tests are implemented; advisory mapping is "
            "partially checked from the export; every upgrade is proposed and "
            "blocked pending path-level approval."
        ),
    }


def markdown_escape(value: Any) -> str:
    """Escape a value for a Markdown table cell."""

    if value is None:
        return "null"
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(plan: dict[str, Any]) -> str:
    """Render the plan as reviewer-facing Markdown."""

    lines: list[str] = []
    lines.append("# Wave 04 Workstream E — Dependency Upgrade Plan — 2026-11-29")
    lines.append("")
    lines.append("**Mission:** `GULA-MASTER-EXECUTION-2026-001`")
    lines.append(f"**Plan ID:** `{plan['plan_id']}`")
    lines.append(f"**Generated:** `{plan['generated_at_utc']}`")
    lines.append(f"**Source export HEAD:** `{plan['wave03_export_head']}`")
    lines.append("**Posture:** `HOLD=TRUE`; `PROPOSED / NOT APPLIED`")
    lines.append("")
    lines.append(
        "No closure is claimed. This plan is not SLSA, not certified, awards no "
        "gate, and makes no `production_ready` claim."
    )
    lines.append("")
    lines.append("## 1. Approval boundary")
    lines.append("")
    lines.append(plan["approval_boundary"])
    lines.append("")
    lines.append(
        "All reachability verdicts in the export are `disabled`; any runtime or "
        f"production label is `{REACHABILITY}`, not observed exploitability."
    )
    lines.append("")
    lines.append("## 2. Export counts")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---:|")
    for key, value in plan["counts"].items():
        if isinstance(value, dict):
            rendered = ", ".join(f"{name}={count}" for name, count in value.items())
        else:
            rendered = str(value)
        lines.append(f"| {markdown_escape(key)} | {markdown_escape(rendered)} |")
    lines.append("")
    lines.append(
        "The open totals are 381 alerts: 20 critical, 191 high, 142 medium, "
        "28 low. No alert was dismissed, assigned, or modified."
    )
    lines.append("")
    lines.append("## 3. Exact open critical rows (20)")
    lines.append("")
    lines.append(
        "| Alert | Package | Installed | First patched | Relationship | Scope | "
        "Manifest | File state | Breaking | GHSA |"
    )
    lines.append("|---:|---|---|---|---|---|---|---|---|---|")
    for row in plan["critical_rows"]:
        lines.append(
            "| {alert_number} | {package} | {installed} | {patched} | {rel} | "
            "{scope} | {manifest} | {file_state} | {breaking} | {ghsa} |".format(
                alert_number=row["alert_number"],
                package=markdown_escape(row["package"]),
                installed=markdown_escape(row["installed_version"]),
                patched=markdown_escape(row["first_patched_version"]),
                rel=markdown_escape(row["relationship"]),
                scope=markdown_escape(row["scope"]),
                manifest=markdown_escape(row["manifest_path"]),
                file_state=markdown_escape(row["file_state"]),
                breaking=markdown_escape(row["breaking_assessment"]),
                ghsa=markdown_escape(row["ghsa_id"]),
            )
        )
    lines.append("")
    lines.append(
        "The critical set is shell-quote #606; proxy-addr #609/#611/#608/#610; "
        "Pillow #659/#668/#713/#730/#735/#744/#748/#765/#770/#779; certifi "
        "#835/#839; Bouncy Castle #526; tinypool #697/#698."
    )
    lines.append("")
    lines.append("## 4. High-priority open high subset (PROPOSED / NOT APPLIED)")
    lines.append("")
    lines.append(
        "Selection: open high alerts in auth/crypto/API/internet-facing domains, "
        "P0/P1/P1_REVIEW priority, at most two rows per package, ordered by "
        "package and alert number. UNKNOWN first-patched values are preserved."
    )
    lines.append("")
    lines.append(
        "| Alert | Package | Domain | Installed | First patched | Manifest | "
        "File state | Breaking | Approval owner | Inert proposed command |"
    )
    lines.append("|---:|---|---|---|---|---|---|---|---|---|")
    for row in plan["high_priority_rows"]:
        lines.append(
            "| {number} | {package} | {domain} | {installed} | {patched} | "
            "{manifest} | {state} | {breaking} | {owner} | {command} |".format(
                number=row["alert_number"],
                package=markdown_escape(row["package"]),
                domain=markdown_escape(row["domain"]),
                installed=markdown_escape(row["installed_version"]),
                patched=markdown_escape(row["first_patched_version"]),
                manifest=markdown_escape(row["manifest_path"]),
                state=markdown_escape(row["file_state"]),
                breaking=markdown_escape(row["breaking_assessment"]),
                owner=markdown_escape(row["approval_owner"]),
                command=markdown_escape(row["proposed_command_string"]),
            )
        )
    lines.append("")
    lines.append("## 5. Protected paths (read only in this workstream)")
    lines.append("")
    lines.append("| Path | SHA-256 | Planning state |")
    lines.append("|---|---|---|")
    for row in plan["protected_paths"]:
        lines.append(f"| `{row['path']}` | `{row['sha256']}` | {row['planning_file_state']} |")
    lines.append("")
    lines.append("## 6. Blockers and residuals")
    lines.append("")
    lines.append(
        "- `DIRTY_PROTECTED`: pre-existing uncommitted work must be preserved "
        "and reconciled before any edit."
    )
    lines.append(
        "- `CLEAN_BUT_UNASSIGNED_BLOCKED`: no write ownership has been granted for these paths."
    )
    for residual in plan["residuals"]:
        lines.append(f"- {residual}")
    lines.append("")
    lines.append("## 7. Reproduce (read-only)")
    lines.append("")
    lines.append("```bash")
    lines.append(
        "PYTHONDONTWRITEBYTECODE=1 /home/samertts/.cache/gula-int-py312/bin/python "
        "scripts/dependency_upgrade_plan_wave04.py "
        "--alerts /tmp/opencode/wave03_deps/alerts_all.json "
        "--matrix /tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv "
        "--repo /home/samertts/workspace/projects/gula-integration "
        "--out-dir /tmp/opencode/wave04_e"
    )
    lines.append("```")
    lines.append("")
    lines.append(f"## 8. Disposition — {plan['disposition']}")
    lines.append("")
    return "\n".join(lines)


def write_outputs(plan: dict[str, Any], out_dir: Path) -> dict[str, Path]:
    """Write the JSON and Markdown plan artifacts into the output directory."""

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "upgrade_plan.json"
    markdown_path = out_dir / "upgrade_plan.md"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(plan, handle, indent=2, sort_keys=True)
        handle.write("\n")
    markdown_path.write_text(render_markdown(plan), encoding="utf-8")
    return {"json": json_path, "markdown": markdown_path}


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alerts", type=Path, default=DEFAULT_ALERTS)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    return parser.parse_args()


def main() -> int:
    """Generate the plan and print a compact summary."""

    args = parse_args()
    plan = build_plan(args.alerts, args.matrix, args.repo)
    paths = write_outputs(plan, args.out_dir)
    summary = {
        "critical_rows": plan["counts"]["critical_rows"],
        "high_priority_rows": plan["counts"]["high_priority_rows"],
        "open_alerts": plan["counts"]["open_alerts"],
        "outputs": {key: str(value) for key, value in paths.items()},
        "status": PLAN_STATUS,
    }
    sys.stdout.write(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
