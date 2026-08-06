import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_admin
from app.core.logging import log_event
from app.db.base import get_db
from app.models.user import User
from app.schemas.admin import UserAdminOut

router = APIRouter(prefix="/admin/users", tags=["admin-users"])


@router.get("", response_model=list[UserAdminOut])
async def list_users(
    pending_only: bool = False,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    stmt = select(User).order_by(User.created_at.desc())
    if pending_only:
        stmt = stmt.where(User.is_approved.is_(False))
    users = (await db.execute(stmt)).scalars().all()
    return users


@router.post("/{user_id}/approve", response_model=UserAdminOut)
async def approve_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compte introuvable")
    user.is_approved = True
    user.is_active = True
    await db.commit()
    await db.refresh(user)
    log_event("user_approved", user_id=str(user.id), approved_by=str(admin.id))
    return user


@router.post("/{user_id}/suspend", response_model=UserAdminOut)
async def suspend_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compte introuvable")
    user.is_active = False
    await db.commit()
    await db.refresh(user)
    log_event("user_suspended", user_id=str(user.id), suspended_by=str(admin.id))
    return user
