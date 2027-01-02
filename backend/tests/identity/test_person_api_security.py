"""Tests for citizen-only person profile access."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.identity.api import persons as persons_api
from app.identity.api.workspaces import NiamActor


def _actor(person_id: str | None = "person-1") -> NiamActor:
    return NiamActor(
        account=SimpleNamespace(id="account-1", person_id=person_id),
        session=SimpleNamespace(id="session-1", uuid="session-uuid"),
    )


class _PersonService:
    person = None

    def __init__(self, db):
        self.db = db

    async def get_person(self, person_id):
        return self.person if self.person and self.person.id == person_id else None

    async def get_person_by_uuid(self, person_uuid):
        return self.person if self.person and self.person.uuid == person_uuid else None


@pytest.mark.asyncio
async def test_person_create_route_rejects_generic_record_creation():
    with pytest.raises(HTTPException) as error:
        await persons_api.create_person(actor=_actor())
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_person_me_returns_only_authenticated_citizens_profile(monkeypatch):
    person = SimpleNamespace(
        id="person-1",
        uuid="person-uuid-1",
        given_name="Test",
        family_name="Citizen",
        is_active=True,
    )
    _PersonService.person = person
    monkeypatch.setattr(persons_api, "PersonService", _PersonService)

    result = await persons_api.get_my_person(actor=_actor(), db=object())

    assert result == {
        "uuid": "person-uuid-1",
        "given_name": "Test",
        "family_name": "Citizen",
    }


@pytest.mark.asyncio
async def test_person_uuid_route_denies_another_citizens_person(monkeypatch):
    person = SimpleNamespace(
        id="person-2",
        uuid="person-uuid-2",
        given_name="Other",
        family_name="Citizen",
        is_active=True,
    )
    _PersonService.person = person
    monkeypatch.setattr(persons_api, "PersonService", _PersonService)

    with pytest.raises(HTTPException) as error:
        await persons_api.get_person(
            "person-uuid-2",
            actor=_actor("person-1"),
            db=object(),
        )

    assert error.value.status_code == 404
