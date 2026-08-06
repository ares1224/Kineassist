import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.base import get_db
from app.models.conversation import Conversation
from app.models.events import FeedbackEvent
from app.models.message import Message
from app.models.user import User
from app.pii.detector import anonymize

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackCreate(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    rating: str = Field(pattern="^(positive|negative)$")
    reason_category: str | None = Field(default=None, max_length=60)
    comment: str | None = Field(default=None, max_length=1000)


@router.post("", status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = (
        await db.execute(select(Conversation).where(Conversation.id == payload.conversation_id))
    ).scalar_one_or_none()
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation introuvable")

    message = (
        await db.execute(select(Message).where(Message.id == payload.message_id))
    ).scalar_one_or_none()
    if message is None or message.conversation_id != conversation.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message introuvable")

    # Le commentaire libre passe par l'anonymiseur avant stockage, comme tout
    # contenu clinique potentiel (section 4) ; s'il est à haut risque, il est refusé.
    safe_comment = None
    if payload.comment:
        anonymization = anonymize(payload.comment)
        if anonymization.blocked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Le commentaire semble contenir une donnée identifiante ; merci de le reformuler.",
            )
        safe_comment = anonymization.cleaned_text

    feedback = FeedbackEvent(
        conversation_id=conversation.id,
        message_id=message.id,
        user_id=user.id,
        rating=payload.rating,
        reason_category=payload.reason_category,
        comment=safe_comment,
    )
    db.add(feedback)
    await db.commit()
    return {"status": "ok"}
