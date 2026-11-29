"""Wave 04 public health test fixtures (synthetic, in-memory)."""

from __future__ import annotations

import pytest

from tests.wave03_functional.support import InMemorySession
from tests.wave04_public_health.support import Wave04AuditWriter


@pytest.fixture
def in_memory_session() -> InMemorySession:
    return InMemorySession()


@pytest.fixture
def wave04_audit_writer() -> Wave04AuditWriter:
    return Wave04AuditWriter()
