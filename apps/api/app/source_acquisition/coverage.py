"""Rapport de couverture documentaire par spécialité (sections 23/30/39).

Usage :
    python -m app.source_acquisition.coverage --specialty vestibular

Le score de couverture affiché n'est PAS une statistique clinique : c'est un
indicateur interne, calculé selon un critère transparent et documenté ci-
dessous (jamais un jugement de qualité scientifique). Limite connue : le
comptage se fait sur `subspecialty` (le terme taxonomique dominant d'un
document, section 17) — un document qui aborde un sujet sans que ce soit
son thème principal n'est pas compté pour ce sujet.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.models.knowledge import DocumentStatus, KnowledgeDocument

# Cible indicative de documents `validated`/`indexed` pour atteindre 100 %
# de couverture sur un sujet — volontairement plus élevée pour les sujets
# les plus centraux (VPPB, hypofonction, red flags) que pour les sujets
# secondaires. Un chiffre arbitraire mais transparent et modifiable ici,
# jamais un jugement clinique.
_TOPIC_TARGETS: dict[str, int] = {
    "vppb_posterior": 6, "vppb_horizontal": 6, "vppb_anterior": 4,
    "uvh": 6, "bvh": 6, "vestibular_neuritis": 5, "acute_vestibular_syndrome": 5,
    "vestibular_migraine": 5, "pppd": 5, "menieres_disease": 4,
    "presbyvestibulopathy": 3, "post_concussion_vestibular": 4, "central_vestibular": 4,
    "vestibular_rehab_general": 6, "dix_hallpike": 3, "hit": 3, "vhit": 3,
    "vor_adaptation": 4, "vestibular_habituation_exercises": 3,
}

_EVIDENCE_BUCKETS: dict[str, tuple[str, ...]] = {
    "guidelines": ("guideline", "practice guideline", "recommandation"),
    "systematic_reviews": ("systematic review", "revue systématique", "méta-analyse", "meta-analysis"),
    "rct": ("randomized controlled trial", "essai contrôlé randomisé"),
    "diagnostic_studies": ("diagnostic accuracy", "étude diagnostique"),
}


@dataclass
class TopicCoverage:
    topic_id: str
    validated_count: int = 0
    candidate_count: int = 0
    retracted_count: int = 0
    newest_year: int | None = None
    by_evidence_type: dict[str, int] = field(default_factory=dict)

    @property
    def target(self) -> int:
        return _TOPIC_TARGETS.get(self.topic_id, 3)

    @property
    def coverage_score(self) -> int:
        return min(100, round(100 * self.validated_count / self.target)) if self.target else 0

    @property
    def coverage_level(self) -> str:
        """Étiquette qualitative (section 39/71) — ne dépend pas seulement du
        nombre de documents : la présence d'au moins une recommandation ou
        revue systématique compte davantage que plusieurs études isolées.
        """
        if self.validated_count == 0:
            return "absente"
        has_strong_evidence = bool(
            self.by_evidence_type.get("guidelines") or self.by_evidence_type.get("systematic_reviews")
        )
        if has_strong_evidence and self.coverage_score >= 70:
            return "forte"
        if has_strong_evidence or self.coverage_score >= 40:
            return "partielle"
        return "faible"


def _bucket_for(document: KnowledgeDocument) -> str | None:
    text = f"{document.study_design or ''} {document.publication_type or ''}".lower()
    for bucket, needles in _EVIDENCE_BUCKETS.items():
        if any(n in text for n in needles):
            return bucket
    return None


async def compute_coverage(specialty: str) -> list[TopicCoverage]:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as db:
        topics = sorted(_TOPIC_TARGETS)
        rows = (
            await db.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.specialty == specialty,
                    KnowledgeDocument.subspecialty.is_not(None),
                )
            )
        ).scalars().all()

        by_topic: dict[str, TopicCoverage] = {t: TopicCoverage(topic_id=t) for t in topics}
        for doc in rows:
            coverage = by_topic.setdefault(doc.subspecialty, TopicCoverage(topic_id=doc.subspecialty))
            if doc.status in (DocumentStatus.VALIDATED, DocumentStatus.INDEXED) and not doc.is_retracted:
                coverage.validated_count += 1
                bucket = _bucket_for(doc)
                if bucket:
                    coverage.by_evidence_type[bucket] = coverage.by_evidence_type.get(bucket, 0) + 1
                year = doc.publication_date.year if doc.publication_date else None
                if year and (coverage.newest_year is None or year > coverage.newest_year):
                    coverage.newest_year = year
            elif doc.status == DocumentStatus.CLINICAL_REVIEW:
                coverage.candidate_count += 1
            if doc.is_retracted:
                coverage.retracted_count += 1

        return sorted(by_topic.values(), key=lambda c: c.topic_id)


def print_report(specialty: str, topics: list[TopicCoverage]) -> None:
    print(f"Couverture documentaire — spécialité : {specialty}")
    print(
        "Ces chiffres sont un indicateur interne de couverture, pas une évaluation clinique "
        "(voir docstring de app.source_acquisition.coverage).\n"
    )
    header = (
        f"{'Sujet':<32}{'Validés':>8}{'Candidats':>11}{'Rétractés':>11}{'Récent':>8}"
        f"{'GL':>4}{'RS':>4}{'RCT':>5}{'Dx':>4}{'Couverture':>12}{'Niveau':>10}"
    )
    print(header)
    print("-" * len(header))
    for t in topics:
        if t.validated_count == 0 and t.candidate_count == 0 and t.retracted_count == 0:
            continue
        bar_filled = round(t.coverage_score / 10)
        # Caractères ASCII plutôt que blocs Unicode : la console Windows par
        # défaut (cp1252) échoue sinon à l'encodage selon la configuration.
        bar = "#" * bar_filled + "." * (10 - bar_filled)
        gl = t.by_evidence_type.get("guidelines", 0)
        rs = t.by_evidence_type.get("systematic_reviews", 0)
        rct = t.by_evidence_type.get("rct", 0)
        dx = t.by_evidence_type.get("diagnostic_studies", 0)
        print(
            f"{t.topic_id:<32}{t.validated_count:>8}{t.candidate_count:>11}{t.retracted_count:>11}"
            f"{(t.newest_year or '—'):>8}{gl:>4}{rs:>4}{rct:>5}{dx:>4}  {bar} {t.coverage_score:>3}%"
            f"{t.coverage_level:>10}"
        )
    print(
        "\nGL = recommandations/guidelines, RS = revues systématiques/méta-analyses, "
        "RCT = essais contrôlés randomisés, Dx = études diagnostiques."
    )
    print(
        "\nCouverture documentaire en évolution, fondée sur des sources validées. "
        "Un sujet absent du tableau n'a encore aucun document (validé ou candidat)."
    )


def main() -> None:
    # La console Windows par défaut n'est pas toujours en UTF-8 : les
    # accents français provoqueraient sinon une UnicodeEncodeError selon la
    # configuration du terminal (déjà rencontré avec d'autres scripts CLI
    # de ce dépôt).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Rapport de couverture documentaire")
    parser.add_argument("--specialty", default="vestibular")
    args = parser.parse_args()

    topics = asyncio.run(compute_coverage(args.specialty))
    print_report(args.specialty, topics)


if __name__ == "__main__":
    main()
