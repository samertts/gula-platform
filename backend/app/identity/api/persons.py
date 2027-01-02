from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_niam_db as get_db
from app.identity.api.workspaces import NiamActor, get_current_niam_actor
from app.identity.services.person_service import PersonService

router = APIRouter(prefix="/persons", tags=["NIAM Persons"])


@router.post("/", status_code=status.HTTP_403_FORBIDDEN)
async def create_person(
    actor: NiamActor = Depends(get_current_niam_actor),
) -> None:
    """Generic Person creation is disabled.

    Citizen Person/Identity/Account registration must be created atomically by
    the verified onboarding workflow. A general API must never accept a
    caller-supplied national_id_hash or create an unverified canonical person.
    """
    del actor
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Person records can only be created through verified citizen onboarding.",
    )


@router.get("/me")
async def get_my_person(
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    person_id = actor.account.person_id
    if not person_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citizen profile not found",
        )
    person = await PersonService(db).get_person(person_id)
    if person is None or not person.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citizen profile not found",
        )
    return {
        "uuid": person.uuid,
        "given_name": person.given_name,
        "family_name": person.family_name,
    }


@router.get("/{person_uuid}")
async def get_person(
    person_uuid: str,
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    person = await PersonService(db).get_person_by_uuid(person_uuid)
    if (
        person is None
        or not person.is_active
        or not actor.account.person_id
        or person.id != actor.account.person_id
    ):
        # Return the same result for nonexistent and non-owned records.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citizen profile not found",
        )
    return {
        "uuid": person.uuid,
        "given_name": person.given_name,
        "family_name": person.family_name,
    }
