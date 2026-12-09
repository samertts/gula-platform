#!/usr/bin/env bash
# Build the documented, CI-compatible, reproducible verification environment.
#
# Canonical versions (repository-declared, not invented here):
#   Python 3.12        -> pyproject.toml requires-python, CI setup-python
#   Dependency set     -> backend/requirements-lock.txt (fully pinned)
#   SQLAlchemy 2.0.51  -> requirements-lock.txt; ships sqlalchemy.ext.mypy.plugin
#   MyPy 2.3.0         -> .github/workflows/quality-changed-files.yml
#   Ruff 0.16.2        -> .github/workflows/quality-changed-files.yml
#
# The environment is written outside the worktree by default so verification
# does not dirty the repository. No project dependency files are modified by
# this script and no versions are resolved at install time: the lock file is
# authoritative.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"
VENV_DIR="${GULA_VERIFY_VENV:-/tmp/opencode/gula-verify-py312}"
REQ_LOCK="$REPO_ROOT/backend/requirements-lock.txt"
GATE="$REPO_ROOT/scripts/quality_changed_files_gate.py"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "ERROR: $PYTHON_BIN not found; set PYTHON_BIN to a Python 3.12 executable" >&2
    exit 1
fi

if ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)'; then
    echo "ERROR: $PYTHON_BIN is not Python 3.12" >&2
    exit 1
fi

for f in "$REQ_LOCK" "$GATE"; do
    if [[ ! -f "$f" ]]; then
        echo "ERROR: missing $f" >&2
        exit 1
    fi
done

version_ok() {
    "$VENV_DIR/bin/python" - <<'PY' >/dev/null 2>&1
from importlib.metadata import version
import sys

import lxml  # noqa: F401
import mypy.build  # noqa: F401  (must precede pydantic.mypy imports)
import pydantic.mypy  # noqa: F401
import signxml  # noqa: F401
import sqlalchemy
import sqlalchemy.ext.mypy.plugin  # noqa: F401

assert sys.version_info[:2] == (3, 12)
assert version("pip") == "26.3"
assert version("SQLAlchemy") == "2.0.51"
assert version("mypy") == "2.3.0"
assert version("ruff") == "0.16.2"
assert version("signxml") == "5.4.0"
assert version("lxml") == "6.2.1"
assert version("psycopg") == "3.3.9"
PY
}

if [[ -x "$VENV_DIR/bin/python" ]] && version_ok; then
    echo "Verification environment already canonical: $VENV_DIR"
else
    echo "Creating canonical verification environment: $VENV_DIR"
    "$PYTHON_BIN" -m venv --clear "$VENV_DIR"
    "$VENV_DIR/bin/python" -m pip install "pip==26.3"
    "$VENV_DIR/bin/python" -m pip install -r "$REQ_LOCK"
    "$VENV_DIR/bin/python" -m pip install "mypy==2.3.0" "ruff==0.16.2"
fi

version_ok || {
    echo "ERROR: verification environment failed canonical version checks" >&2
    exit 1
}

"$VENV_DIR/bin/python" - <<'PY'
from importlib.metadata import version
import sys

import lxml
import mypy.build  # noqa: F401  (must precede pydantic.mypy imports)
import pydantic.mypy  # noqa: F401
import signxml
import sqlalchemy
import sqlalchemy.ext.mypy.plugin  # noqa: F401

print(f"python={sys.version.split()[0]}")
print(f"sqlalchemy={sqlalchemy.__version__} ({sqlalchemy.__file__})")
print(f"mypy={version('mypy')}")
print(f"ruff={version('ruff')}")
print(f"signxml={version('signxml')} lxml={version('lxml')}")
print(f"psycopg={version('psycopg')}")
print("sqlalchemy.ext.mypy.plugin=OK")
print("pydantic.mypy=OK")
PY

echo "Environment ready: $VENV_DIR"
echo "Run the official gate with:"
echo "  $VENV_DIR/bin/python $GATE --base-ref <base> --head-ref <head>"
