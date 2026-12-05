"""P0-D01 / P1 regression: Health Core support modules must ship with the code.

PR #320 tracked ``app/health_core/reliability/durable_queue.py`` and the
terminology package but omitted the Health Core support modules they import.
A clean checkout therefore failed at import time because the missing modules
existed only as untracked working-tree files.

These tests fail when a required support module is absent from Git or cannot be
imported from a clean ``git archive`` checkout.  All imports here are
stdlib-only, so the clean-checkout check runs with ``python -S`` (no site
packages) and proves there is no hidden third-party or working-tree dependency
for the queue's support closure.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"

# Focused P1 closure: the modules that ``durable_queue`` and the tracked
# terminology package import, including every module named by the P1 finding.
P1_SUPPORT_MODULES: dict[str, str] = {
    "app.health_core.common": "app/health_core/common/__init__.py",
    "app.health_core.common.errors": "app/health_core/common/errors.py",
    "app.health_core.common.event_types": "app/health_core/common/event_types.py",
    "app.health_core.common.events": "app/health_core/common/events.py",
    "app.health_core.common.ids": "app/health_core/common/ids.py",
    "app.health_core.reliability": "app/health_core/reliability/__init__.py",
    "app.health_core.reliability.audit": "app/health_core/reliability/audit.py",
    "app.health_core.reliability.errors": "app/health_core/reliability/errors.py",
    "app.health_core.reliability.hashing": "app/health_core/reliability/hashing.py",
    "app.health_core.reliability.durable_queue": ("app/health_core/reliability/durable_queue.py"),
    "app.health_core.terminology": "app/health_core/terminology/__init__.py",
    "app.health_core.terminology.curated": "app/health_core/terminology/curated.py",
    "app.health_core.terminology.errors": "app/health_core/terminology/errors.py",
    "app.health_core.terminology.ports": "app/health_core/terminology/ports.py",
    "app.health_core.terminology.registry": "app/health_core/terminology/registry.py",
}

_IMPORT_SCRIPT = (
    "import importlib, json, sys\n"
    "print(json.dumps({m: importlib.import_module(m).__file__ for m in sys.argv[1:]}))\n"
)


def _git_metadata_available() -> bool:
    return (REPO_ROOT / ".git").exists()


def test_health_core_support_modules_are_tracked_in_git() -> None:
    """No required Health Core support module may depend on an untracked file."""
    if not _git_metadata_available():
        pytest.skip("git metadata is unavailable in this test environment")

    paths = sorted(f"backend/{relative}" for relative in P1_SUPPORT_MODULES.values())
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", *paths],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"Required Health Core support modules are not tracked by Git:\n{result.stderr}"
    )


def test_health_core_support_modules_import_from_clean_git_archive(tmp_path: Path) -> None:
    """A ``git archive`` checkout (tracked files only) must import the closure."""
    if not _git_metadata_available():
        pytest.skip("git metadata is unavailable in this test environment")

    archive = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD", "backend/app"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )
    assert archive.returncode == 0, archive.stderr.decode("utf-8", "replace")

    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(tmp_path, filter="data")

    clean_backend = tmp_path / "backend"
    clean_env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(clean_backend),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
    }
    result = subprocess.run(
        [sys.executable, "-S", "-c", _IMPORT_SCRIPT, *P1_SUPPORT_MODULES],
        cwd=clean_backend,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        "Clean-checkout import of Health Core support modules failed:\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )

    resolved = json.loads(result.stdout)
    clean_root = clean_backend.resolve()
    for module_name, module_path in resolved.items():
        assert Path(module_path).resolve().is_relative_to(clean_root), (
            f"{module_name} resolved outside the clean checkout: {module_path}"
        )
