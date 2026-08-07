"""Modèle d'une entrée du catalogue de requêtes (section 15)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class QueryCatalogEntry(BaseModel):
    id: str
    title: str
    specialty: str
    objective: str
    query: str
    databases: list[str] = Field(default_factory=lambda: ["pubmed"])
    publication_types: list[str] = Field(default_factory=list)
    priority: int = 3
    frequency: str = "monthly"  # "weekly" | "monthly"
    active: bool = True
    last_run_at: datetime | None = None
