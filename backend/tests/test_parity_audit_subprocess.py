"""DB-DRIFT-013: parity auditor subprocess is a database-dependent integration test (documented baseline).

Requires reachable PostgreSQL baseline 127.0.0.1:55434/gula_parity (read-only). If unavailable, test is SKIPPED
with explicit BLOCKED evidence (not a passed unit test).
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "parity_audit_dbdrift002.py"
BASELINE_HOST = "127.0.0.1"
BASELINE_PORT = 55434
BASELINE_DB = "gula_parity"


def _baseline_reachable(host: str, port: int, timeout: float = 2.0) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, "tcp_ok"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:160]}"


@pytest.mark.skipif(not SCRIPT.exists(), reason="auditor script missing")
def test_parity_audit_subprocess_integration_requires_55434_gula_parity(tmp_path: Path):
    """Integration: subprocess auditor against documented baseline 127.0.0.1:55434/gula_parity (read-only)."""
    ok, detail = _baseline_reachable(BASELINE_HOST, BASELINE_PORT)
    if not ok:
        pytest.skip(
            "BLOCKED (Workstream F/subprocess integration): documented baseline PostgreSQL "
            f"{BASELINE_HOST}:{BASELINE_PORT}/{BASELINE_DB} unreachable (read-only). Evidence: {detail}. "
            "No silent substitution to other DBs."
        )
    out = tmp_path / "parity_subproc"
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": ".:backend",
            "ENVIRONMENT": "development",
            "REFRESH_TOKEN_SECRET": "dummy-drift-002-secret",
            "AUDIT_ANCHOR_KEY": "dummy",
            "REDIS_URL": "redis://localhost:6379/0",
            "BASE_URL": "https://localhost",
            "ALLOWED_ORIGINS": "http://localhost",
            "DATABASE_URL": f"postgresql://postgres:postgres@{BASELINE_HOST}:{BASELINE_PORT}/{BASELINE_DB}",
        }
    )
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--output-dir", str(out)],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, f"stderr:\n{proc.stderr}\nstdout tail:\n{proc.stdout[-2000:]}"
    jpath = out / "SCHEMA_PARITY_REPORT.json"
    assert jpath.exists()
    data = json.loads(jpath.read_text())
    assert data["meta"]["orm_table_count"] == 27
    assert len(data["tables"]) == 27
    assert (out / "SCHEMA_PARITY_REPORT.csv").exists()
    assert (out / "SCHEMA_PARITY_REPORT.md").exists()
    assert "PharmacyBase.metadata" in proc.stderr or "parity mode" in proc.stderr
