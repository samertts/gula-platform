"""Owned pytest fixtures for Wave 04 Workstream F.

This file deliberately contains no warning filters, skip hooks, deselection hooks
or marker mutations. Fixtures only construct labelled in-memory boundaries and
guarantee that shared-event subscriptions installed by a test are removed.
"""

from __future__ import annotations

import pytest

from .support import new_event_harness, new_fixtures


@pytest.fixture
def wave04_f_fixtures():
    """Fresh primary-tenant synthetic persistence boundary."""
    return new_fixtures()


@pytest.fixture
def wave04_f_event_harness():
    """Fresh shared-event capture plus canonical in-memory kernel bus."""
    harness = new_event_harness()
    try:
        yield harness
    finally:
        harness.close()
