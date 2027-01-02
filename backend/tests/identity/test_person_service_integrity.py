"""Person service integrity tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.identity.services.person_service import PersonService


@pytest.mark.asyncio
async def test_person_creation_leaves_primary_key_to_database_repository():
    captured = {}

    class _Repository:
        def __init__(self, session):
            self.session = session

        async def create(self, person):
            captured["person"] = person
            # SQLAlchemy column defaults are applied by the INSERT/flush.
            assert person.id is None
            person.id = "01H00000000000000000000000"
            return person

    service = PersonService(SimpleNamespace())
    service.repo = _Repository(SimpleNamespace())

    person = await service.create_person(
        given_name="Synthetic",
        family_name="Citizen",
    )

    assert person.id == "01H00000000000000000000000"
    assert person.uuid
    assert captured["person"] is person
