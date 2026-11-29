"""Regression tests for secure invoice PDF temporary-file handling."""
from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path

import pytest
from app.insurance.financial.engine import InvoiceGenerator


@pytest.fixture
def generator() -> InvoiceGenerator:
    return InvoiceGenerator(None)  # type: ignore[arg-type]


def _redirect_tempdir(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(directory))


def test_generate_invoice_pdf_uses_unique_private_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    _redirect_tempdir(monkeypatch, tmp_path)

    first = Path(generator.generate_invoice_pdf("INV-1"))
    second = Path(generator.generate_invoice_pdf("INV-1"))

    assert first != second
    assert first.parent == tmp_path
    assert second.parent == tmp_path
    assert first.name.startswith("invoice_INV-1_")
    assert first.suffix == ".pdf"
    assert stat.S_IMODE(first.stat().st_mode) == 0o600
    assert stat.S_IMODE(second.stat().st_mode) == 0o600
    assert json.loads(first.read_text(encoding="utf-8"))["invoice_id"] == "INV-1"


def test_generate_invoice_pdf_sanitizes_traversal_prefix(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    _redirect_tempdir(monkeypatch, tmp_path)

    path = Path(generator.generate_invoice_pdf("../../etc/passwd"))

    assert path.parent == tmp_path
    assert ".." not in path.name
    assert "/" not in path.name
    assert json.loads(path.read_text(encoding="utf-8"))["invoice_id"] == "../../etc/passwd"


def test_generate_invoice_pdf_uses_unknown_prefix_for_empty_id(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    _redirect_tempdir(monkeypatch, tmp_path)

    path = Path(generator.generate_invoice_pdf("///"))

    assert path.parent == tmp_path
    assert path.name.startswith("invoice_unknown_")
    assert os.path.basename(str(path)) == path.name
