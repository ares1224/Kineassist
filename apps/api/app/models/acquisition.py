"""Reprise après interruption d'une campagne d'acquisition (section 28).

Une seule ligne par exécution de `python -m app.source_acquisition.run` pour
une requête donnée : permet de reprendre après fermeture du terminal, panne
réseau, limite API ou crash, sans tout recommencer. Voir
`app.source_acquisition.checkpoint`.
"""

from __future__ import annotations

import enum

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enum_utils import pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AcquisitionRunStatus(str, enum.Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    FAILED = "failed"


class AcquisitionRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "acquisition_runs"

    specialty: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    query_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(60), nullable=False)  # "pubmed" | "europe_pmc"
    status: Mapped[AcquisitionRunStatus] = mapped_column(
        pg_enum(AcquisitionRunStatus, "acquisition_run_status"), default=AcquisitionRunStatus.RUNNING
    )

    # Curseur de reprise : dernier identifiant externe traité + décalage de
    # pagination — suffisant pour reprendre `esearch`/Europe PMC là où
    # l'exécution précédente s'est arrêtée, sans tout re-parcourir.
    cursor_offset: Mapped[int] = mapped_column(Integer, default=0)
    last_external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    started_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    candidates_created: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_found: Mapped[int] = mapped_column(Integer, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
