from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app._compat import UTC, to_utc_datetime
from app.database import get_db
from app.identity.api.workspaces import NiamActor, get_current_niam_actor
from app.identity.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["NIAM Sessions"])


def _require_self_account(requested_account_id: str, actor: NiamActor) -> None:
    if requested_account_id != actor.account.id:
        # Do not reveal whether another account exists.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        )


@router.get("/me")
async def list_my_sessions(
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    service = SessionService(db)
    now = datetime.now(UTC)
    sessions = await service.get_active_sessions(actor.account.id)
    visible_sessions = [
        item
        for item in sessions
        if to_utc_datetime(item.expires_at) > now
    ]
    return {
        "sessions": [
            {
                "uuid": item.uuid,
                "current": item.id == actor.session.id,
                "session_type": item.session_type,
                "started_at": item.started_at.isoformat(),
                "last_activity_at": item.last_activity_at.isoformat(),
                "expires_at": item.expires_at.isoformat(),
            }
            for item in visible_sessions
        ]
    }


@router.get("/account/{account_id}")
async def list_sessions(
    account_id: str,
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    _require_self_account(account_id, actor)
    return await list_my_sessions(actor=actor, db=db)


@router.post("/{session_uuid}/terminate")
async def terminate_session(
    session_uuid: str,
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    service = SessionService(db)
    session = await service.repo.get_by_uuid(session_uuid)
    if session is None or session.account_id != actor.account.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    terminated = await service.terminate(
        session.id,
        reason="user_logout",
        terminated_by=f"account:{actor.account.id}",
        account_id=actor.account.id,
    )
    if not terminated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return {"success": True}


@router.post("/me/terminate-all")
async def terminate_my_sessions(
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    service = SessionService(db)
    await service.terminate_all(
        actor.account.id,
        reason="user_logout_all",
    )
    return {"success": True}


@router.post("/account/{account_id}/terminate-all")
async def terminate_all_sessions(
    account_id: str,
    actor: NiamActor = Depends(get_current_niam_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    _require_self_account(account_id, actor)
    return await terminate_my_sessions(actor=actor, db=db)
