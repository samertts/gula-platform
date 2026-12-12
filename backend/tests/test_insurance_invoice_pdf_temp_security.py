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


def test_generate_invoice_pdf_uses_unique_private_files(
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    first = Path(generator.generate_invoice_pdf("INV-1", directory=str(tmp_path)))
    second = Path(generator.generate_invoice_pdf("INV-1", directory=str(tmp_path)))

    assert first != second
    assert first.parent == tmp_path
    assert second.parent == tmp_path
    assert first.name.startswith("invoice_INV-1_")
    assert first.suffix == ".pdf"
    assert stat.S_IMODE(first.stat().st_mode) == 0o600
    assert stat.S_IMODE(second.stat().st_mode) == 0o600
    assert json.loads(first.read_text(encoding="utf-8"))["invoice_id"] == "INV-1"


def test_generate_invoice_pdf_sanitizes_traversal_prefix(
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    path = Path(generator.generate_invoice_pdf("../../etc/passwd", directory=str(tmp_path)))

    assert path.parent == tmp_path
    assert ".." not in path.name
    assert "/" not in path.name
    assert json.loads(path.read_text(encoding="utf-8"))["invoice_id"] == "../../etc/passwd"


def test_generate_invoice_pdf_uses_unknown_prefix_for_empty_id(
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    path = Path(generator.generate_invoice_pdf("///", directory=str(tmp_path)))

    assert path.parent == tmp_path
    assert path.name.startswith("invoice_unknown_")
    assert os.path.basename(str(path)) == path.name


def test_generate_invoice_pdf_refuses_preexisting_symlink(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("do-not-overwrite", encoding="utf-8")
    collision = tmp_path / "invoice_INV-1_collision.pdf"
    collision.symlink_to(victim)
    monkeypatch.setattr(tempfile, "_get_candidate_names", lambda: iter(("collision", "fallback")))

    path = Path(generator.generate_invoice_pdf("INV-1", directory=str(tmp_path)))

    assert path == tmp_path / "invoice_INV-1_fallback.pdf"
    assert collision.is_symlink()
    assert collision.resolve() == victim
    assert victim.read_text(encoding="utf-8") == "do-not-overwrite"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("invalid_id", [123, None, object()])
def test_generate_invoice_pdf_rejects_non_string_id(
    invalid_id: object,
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    with pytest.raises(TypeError, match="invoice_id must be a string"):
        generator.generate_invoice_pdf(invalid_id, directory=str(tmp_path))  # type: ignore[arg-type]


def test_generate_invoice_pdf_path_is_caller_owned_for_cleanup(
    tmp_path: Path,
    generator: InvoiceGenerator,
) -> None:
    path = Path(generator.generate_invoice_pdf("INV-CLEANUP", directory=str(tmp_path)))

    assert path.exists()
    path.unlink()
    assert not path.exists()
