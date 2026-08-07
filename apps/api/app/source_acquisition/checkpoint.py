"""Reprise après interruption (section 28) : une campagne d'acquisition qui
s'arrête en cours (fermeture du terminal, panne réseau, limite API, crash)
doit pouvoir reprendre sans tout recommencer.

Une ligne `AcquisitionRun` par couple (requête, base interrogée) qui n'est
pas encore `completed` est reprise telle quelle (compteurs et curseur
conservés) plutôt que recréée.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.acquisition import AcquisitionRun, AcquisitionRunStatus


async def start_or_resume_run(db: AsyncSession, *, specialty: str, query_id: str, source: str) -> AcquisitionRun:
    existing = (
        await db.execute(
            select(AcquisitionRun).where(
                AcquisitionRun.query_id == query_id,
                AcquisitionRun.source == source,
                AcquisitionRun.status.in_(
                    [AcquisitionRunStatus.RUNNING, AcquisitionRunStatus.INTERRUPTED, AcquisitionRunStatus.FAILED]
                ),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.status = AcquisitionRunStatus.RUNNING
        existing.error_message = None
        await db.commit()
        await db.refresh(existing)
        return existing

    run = AcquisitionRun(
        specialty=specialty,
        query_id=query_id,
        source=source,
        status=AcquisitionRunStatus.RUNNING,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


async def finish_run(
    db: AsyncSession, run: AcquisitionRun, status: AcquisitionRunStatus, *, error_message: str | None = None
) -> None:
    run.status = status
    run.finished_at = datetime.now(timezone.utc)
    run.error_message = error_message
    await db.commit()
