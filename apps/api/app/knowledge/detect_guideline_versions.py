"""Détection de versions successives d'une même famille de guidelines
(sections 5-11 du cahier des charges « provenance/versioning/chunks »).

Usage :
    python -m app.knowledge.detect_guideline_versions --dry-run
    python -m app.knowledge.detect_guideline_versions

Ne fusionne jamais deux documents. Ne décide jamais uniquement sur une
similarité de titre (section 7). Seules les relations `CONFIRMED` (au moins
trois signaux concordants, dont l'organisme commun et une année plus
récente) sont appliquées automatiquement — `supersedes_document_id`/
`superseded_by_id`/`is_current` mis à jour, l'ancienne version restant en
base pour l'historique (section 9). Les relations `PROBABLE` restent
visibles (`guideline_relation_review_required=True`) sans modifier
`is_current` : l'administrateur confirme ou rejette.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
import uuid
from dataclasses import dataclass, field
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.models.knowledge import DocumentStatus, GuidelineRelationConfidence, KnowledgeDocument
from app.services.dedup import normalize_title

_GUIDELINE_MARKERS = ("guideline", "practice guideline", "recommandation", "consensus")
_UPDATE_KEYWORDS = (
    "update", "updated", "revised", "revision", "new edition", "2nd edition", "3rd edition",
    "mise à jour", "actualisation", "actualisée",
)
_WORD_RE = re.compile(r"[a-zàâäéèêëïîôöùûüç0-9]+", re.IGNORECASE)

# Vocabulaire "boilerplate" partagé par de nombreux titres de guidelines
# distinctes du même organisme (ex. Bárány Society : "Diagnostic criteria
# Consensus document of the Classification Committee..." apparaît presque
# à l'identique pour CHAQUE pathologie qu'elle documente) — sans ce filtre,
# deux documents portant sur des pathologies totalement différentes
# obtiennent une similarité de titre artificiellement élevée sur ces seuls
# mots communs, jamais sur le terme médical qui les distingue réellement
# (section 7 : ne jamais décider sur la seule similarité de titre — et ce
# filtre est précisément ce qui évite qu'un partage lexical trompeur soit
# confondu avec une vraie similarité).
_TITLE_BOILERPLATE = {
    "diagnostic", "criteria", "consensus", "document", "clinical", "practice",
    "guideline", "guidelines", "committee", "classification", "society", "update",
    "updated", "definition", "definitions", "statement", "position", "report",
    "international", "barany", "bárány", "for", "and", "the", "of", "on", "an", "in", "a",
}


def _significant_title_words(title: str) -> set[str]:
    words = set(_WORD_RE.findall(normalize_title(title)))
    return {w for w in words if len(w) > 2 and w not in _TITLE_BOILERPLATE}


def _is_guideline(document: KnowledgeDocument) -> bool:
    text = f"{document.study_design or ''} {document.publication_type or ''}".lower()
    return any(marker in text for marker in _GUIDELINE_MARKERS)


def _title_similarity(a: str, b: str) -> float:
    words_a = _significant_title_words(a)
    words_b = _significant_title_words(b)
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / len(words_a | words_b)


@dataclass
class RelationCandidate:
    older_id: uuid.UUID
    newer_id: uuid.UUID
    older_title: str
    newer_title: str
    confidence: GuidelineRelationConfidence
    evidence: list[str] = field(default_factory=list)


def _evaluate_pair(a: KnowledgeDocument, b: KnowledgeDocument) -> RelationCandidate | None:
    """`a`/`b` en ordre quelconque — retourne une relation "b remplace a"
    orientée par date de publication (le plus récent est la nouvelle
    version), ou `None` si aucun signal suffisant n'est trouvé.
    """
    if a.publication_date and b.publication_date:
        older, newer = (a, b) if a.publication_date < b.publication_date else (b, a)
    elif a.publication_date and not b.publication_date:
        older, newer = a, b
    elif b.publication_date and not a.publication_date:
        older, newer = b, a
    else:
        return None  # aucune date connue des deux côtés : pas de sens à ordonner une version

    if older.publication_date and newer.publication_date and older.publication_date >= newer.publication_date:
        return None

    evidence: list[str] = []
    similarity = _title_similarity(older.title, newer.title)
    if similarity < 0.35:
        return None  # signal de titre insuffisant : jamais de relation sur ce seul critère (section 7)
    evidence.append(f"similarité de titre {similarity:.2f}")

    same_org = older.source_id == newer.source_id
    if same_org:
        evidence.append("même organisme éditeur")

    same_theme = bool(older.subspecialty) and older.subspecialty == newer.subspecialty
    if not same_theme:
        same_theme = bool(older.pathology) and older.pathology == newer.pathology
    if same_theme:
        evidence.append("même thème (subspecialty/pathology)")

    newer_title_lower = newer.title.lower()
    has_update_keyword = any(kw in newer_title_lower for kw in _UPDATE_KEYWORDS)
    if has_update_keyword:
        evidence.append("titre indique une mise à jour")

    has_recent_year = bool(older.publication_date and newer.publication_date)
    if has_recent_year:
        evidence.append(f"année plus récente ({newer.publication_date.year} > {older.publication_date.year})")

    strong_signals = sum([same_org, has_update_keyword, same_theme])

    if same_org and similarity >= 0.6 and has_recent_year and (has_update_keyword or same_theme):
        confidence = GuidelineRelationConfidence.CONFIRMED
    elif same_org and similarity >= 0.5 and has_recent_year:
        confidence = GuidelineRelationConfidence.PROBABLE
    elif similarity >= 0.35 and strong_signals >= 1:
        confidence = GuidelineRelationConfidence.MANUAL_REVIEW
    else:
        return None

    return RelationCandidate(
        older_id=older.id, newer_id=newer.id, older_title=older.title, newer_title=newer.title,
        confidence=confidence, evidence=evidence,
    )


@dataclass
class DetectionReport:
    guidelines_inspected: int = 0
    families_detected: int = 0
    confirmed: list[RelationCandidate] = field(default_factory=list)
    probable: list[RelationCandidate] = field(default_factory=list)
    manual_review: list[RelationCandidate] = field(default_factory=list)


async def detect_guideline_versions(specialty: str | None, *, dry_run: bool = True) -> DetectionReport:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    report = DetectionReport()

    async with session_maker() as db:
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.status.in_((DocumentStatus.VALIDATED, DocumentStatus.INDEXED))
        )
        if specialty:
            stmt = stmt.where(KnowledgeDocument.specialty == specialty)
        documents = [d for d in (await db.execute(stmt)).scalars().all() if _is_guideline(d)]
        report.guidelines_inspected = len(documents)

        candidates: list[RelationCandidate] = []
        for a, b in combinations(documents, 2):
            candidate = _evaluate_pair(a, b)
            if candidate is not None:
                candidates.append(candidate)

        families: set[frozenset[uuid.UUID]] = set()
        for c in candidates:
            families.add(frozenset({c.older_id, c.newer_id}))
        report.families_detected = len(families)

        by_id = {d.id: d for d in documents}
        for candidate in candidates:
            if candidate.confidence == GuidelineRelationConfidence.CONFIRMED:
                report.confirmed.append(candidate)
                if not dry_run:
                    older = by_id[candidate.older_id]
                    newer = by_id[candidate.newer_id]
                    family_id = older.guideline_family_id or newer.guideline_family_id or uuid.uuid4()
                    newer.supersedes_document_id = older.id
                    newer.is_current = True
                    newer.guideline_family_id = family_id
                    newer.relation_confidence = GuidelineRelationConfidence.CONFIRMED
                    newer.relation_evidence = candidate.evidence
                    newer.guideline_relation_review_required = False
                    older.superseded_by_id = newer.id
                    older.is_current = False
                    older.guideline_family_id = family_id
            elif candidate.confidence == GuidelineRelationConfidence.PROBABLE:
                report.probable.append(candidate)
                if not dry_run:
                    newer = by_id[candidate.newer_id]
                    newer.relation_confidence = GuidelineRelationConfidence.PROBABLE
                    newer.relation_evidence = candidate.evidence
                    newer.guideline_relation_review_required = True
            else:
                report.manual_review.append(candidate)
                if not dry_run:
                    newer = by_id[candidate.newer_id]
                    newer.relation_confidence = GuidelineRelationConfidence.MANUAL_REVIEW
                    newer.relation_evidence = candidate.evidence
                    newer.guideline_relation_review_required = True

        if not dry_run:
            await db.commit()

    return report


def print_report(report: DetectionReport, dry_run: bool) -> None:
    mode = "DRY-RUN (aucune écriture)" if dry_run else "APPLIQUÉ"
    print(f"Détection de versions de guidelines — {mode}\n")
    print(f"Guidelines inspectées : {report.guidelines_inspected}")
    print(f"Familles candidates détectées : {report.families_detected}\n")

    for label, items in (("CONFIRMED (appliquées)", report.confirmed),
                          ("PROBABLE (revue recommandée)", report.probable),
                          ("MANUAL_REVIEW (revue requise)", report.manual_review)):
        print(f"{label} : {len(items)}")
        for c in items:
            print(f'  "{c.older_title[:70]}" -> "{c.newer_title[:70]}"')
            print(f"    preuves : {', '.join(c.evidence)}")
        print()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Détection de versions successives de guidelines")
    parser.add_argument("--specialty", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    report = asyncio.run(detect_guideline_versions(args.specialty, dry_run=args.dry_run))
    print_report(report, args.dry_run)


if __name__ == "__main__":
    main()
