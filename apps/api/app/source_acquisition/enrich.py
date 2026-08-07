"""Commande de renforcement ciblé de la base de connaissances (sections
41-45, 50 du cahier des charges « renforcement »).

Contrairement à `app.source_acquisition.run` (qui exécute tout le
catalogue), cette commande audite d'abord la couverture existante puis ne
lance que les requêtes pertinentes pour les thèmes les plus faibles
(stratégie « gap-first », par défaut) — réutilise entièrement
l'infrastructure existante (`run_query_pubmed`/`run_query_europe_pmc`,
dédoublonnage, catalogue de requêtes) sans la dupliquer.

Usage :
    python -m app.source_acquisition.enrich --specialty vestibular
    python -m app.source_acquisition.enrich --specialty vestibular --topic pppd
    python -m app.source_acquisition.enrich --specialty vestibular --strategy all

Limite connue et assumée : la correspondance thème -> requête se fait par
recouvrement de mots entre l'identifiant du thème (`subspecialty`, déduit
des documents déjà classés) et l'identifiant/titre de chaque requête du
catalogue — c'est une heuristique, pas une table de correspondance
garantie. Un thème sans requête clairement associée n'est simplement pas
ciblé ; il n'y a pas de repli silencieux vers "toutes les requêtes".
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.source_acquisition.coverage import TopicCoverage, compute_coverage
from app.source_acquisition.query_catalog import QueryCatalogEntry, load_all_queries
from app.source_acquisition.run import AcquisitionSummary, run_query_europe_pmc, run_query_pubmed

# Ordre croissant de priorité de renforcement : on cible d'abord ce qui
# manque totalement, puis ce qui est faible, puis partiel — jamais ce qui
# est déjà fort (section 44 : "éviter le sur-remplissage").
_LEVEL_PRIORITY = {"absente": 0, "faible": 1, "partielle": 2, "forte": 3}


# Mots trop génériques dans ce catalogue pour discriminer un thème d'un
# autre (ex. "vestibular" apparaît dans la quasi-totalité des requêtes
# vestibulaires) : sans ce filtre, un thème comme "vestibular_nuclei" se
# retrouverait associé à des dizaines de requêtes sans rapport réel, sur la
# seule base du mot "vestibular" partagé.
_GENERIC_TOKENS = {
    "vestibular", "vestibulaire", "disorder", "disorders", "overview", "general",
    "syndrome", "test", "tests", "assessment", "clinical", "review", "and", "the",
    "rehabilitation", "rehab",
}


def _topic_tokens(topic_id: str) -> set[str]:
    return {
        t for t in topic_id.replace("-", "_").split("_")
        if len(t) > 2 and t not in _GENERIC_TOKENS
    }


def _query_tokens(query: QueryCatalogEntry) -> set[str]:
    haystack = f"{query.id} {query.title}".lower().replace("-", "_").replace("(", " ").replace(")", " ")
    return {
        t for t in haystack.replace("_", " ").split()
        if len(t) > 2 and t not in _GENERIC_TOKENS
    }


def select_queries_for_topics(
    queries: list[QueryCatalogEntry], topics: list[str]
) -> dict[str, list[QueryCatalogEntry]]:
    """Associe à chaque thème ciblé les requêtes du catalogue dont
    l'identifiant/titre partage au moins un mot significatif avec le thème.
    Une même requête peut être associée à plusieurs thèmes (ex. une requête
    "BPPV overview" est pertinente pour plusieurs sous-types de VPPB).
    """
    by_topic: dict[str, list[QueryCatalogEntry]] = {}
    for topic in topics:
        tokens = _topic_tokens(topic)
        matches = [q for q in queries if tokens & _query_tokens(q)]
        if matches:
            by_topic[topic] = matches
    return by_topic


@dataclass
class EnrichmentReport:
    specialty: str
    strategy: str
    targeted_topics: list[str]
    untargeted_topics: list[str] = field(default_factory=list)
    queries_executed: int = 0
    new_candidates: int = 0
    duplicates: int = 0
    rejected: int = 0
    errors: list[str] = field(default_factory=list)
    coverage_before: list[TopicCoverage] = field(default_factory=list)
    coverage_after: list[TopicCoverage] = field(default_factory=list)


async def run_enrichment(
    specialty: str, *, topic: str | None, strategy: str, max_per_query: int
) -> EnrichmentReport:
    coverage_before = await compute_coverage(specialty)
    all_queries = [q for q in load_all_queries(specialty) if q.active]

    if topic:
        candidate_topics = [topic]
    elif strategy == "gap-first":
        ranked = sorted(coverage_before, key=lambda t: _LEVEL_PRIORITY.get(t.coverage_level, 2))
        candidate_topics = [t.topic_id for t in ranked if t.coverage_level != "forte"]
    else:
        candidate_topics = [t.topic_id for t in coverage_before]

    queries_by_topic = select_queries_for_topics(all_queries, candidate_topics)
    targeted_topics = list(queries_by_topic.keys())
    untargeted_topics = [t for t in candidate_topics if t not in queries_by_topic]

    seen_ids: set[str] = set()
    ordered_queries: list[QueryCatalogEntry] = []
    for t in targeted_topics:
        for q in queries_by_topic[t]:
            if q.id not in seen_ids:
                ordered_queries.append(q)
                seen_ids.add(q.id)

    summary = AcquisitionSummary()
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as db:
        for query in ordered_queries:
            if "pubmed" in query.databases:
                await run_query_pubmed(db, query, max_per_query, summary)
            if "europe_pmc" in query.databases:
                await run_query_europe_pmc(db, query, max_per_query, summary)

    coverage_after = await compute_coverage(specialty)

    return EnrichmentReport(
        specialty=specialty,
        strategy="topic" if topic else strategy,
        targeted_topics=targeted_topics,
        untargeted_topics=untargeted_topics,
        queries_executed=summary.queries_run,
        new_candidates=summary.candidates_created,
        duplicates=summary.duplicates_found,
        rejected=summary.rejected,
        errors=summary.errors,
        coverage_before=coverage_before,
        coverage_after=coverage_after,
    )


def print_report(report: EnrichmentReport) -> None:
    print(f"Enrichissement {report.specialty} terminé (stratégie : {report.strategy})\n")
    print(f"Thèmes ciblés ({len(report.targeted_topics)}) : {', '.join(report.targeted_topics) or '—'}")
    if report.untargeted_topics:
        print(
            f"Thèmes faibles sans requête associée dans le catalogue ({len(report.untargeted_topics)}) : "
            f"{', '.join(report.untargeted_topics)}"
        )

    print(f"\nRequêtes exécutées : {report.queries_executed}")
    print(f"Nouveaux candidats trouvés (statut clinical_review, à valider) : {report.new_candidates}")
    print(f"Doublons détectés (référence externe fusionnée dans un document existant) : {report.duplicates}")
    print(f"Rejetés automatiquement (ex. rétractés) : {report.rejected}")
    if report.errors:
        print(f"Erreurs ({len(report.errors)}) :")
        for err in report.errors:
            print(f"  - {err}")

    before_by_topic = {t.topic_id: t for t in report.coverage_before}
    after_by_topic = {t.topic_id: t for t in report.coverage_after}

    print("\nÉvolution par thème ciblé (candidats en attente vs couverture validée) :")
    any_change = False
    for topic_id in report.targeted_topics:
        before = before_by_topic.get(topic_id, TopicCoverage(topic_id=topic_id))
        after = after_by_topic.get(topic_id, TopicCoverage(topic_id=topic_id))
        candidate_delta = after.candidate_count - before.candidate_count
        if candidate_delta == 0 and before.coverage_level == after.coverage_level:
            continue
        any_change = True
        print(
            f"  {topic_id}: candidats en attente {before.candidate_count} -> {after.candidate_count} "
            f"(+{candidate_delta})  |  couverture validée : {before.coverage_level} -> {after.coverage_level}"
        )
    if not any_change:
        print("  Aucun changement mesurable sur cette exécution.")

    print(
        "\nLes nouveaux candidats restent en attente de revue clinique et ne comptent pas dans la "
        "couverture validée tant qu'un administrateur ne les valide pas explicitement "
        "(section 51 : l'acquisition automatique ne vaut jamais validation clinique)."
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Enrichissement ciblé de la base de connaissances (gap-first par défaut)"
    )
    parser.add_argument(
        "--specialty", default="vestibular", choices=["vestibular", "neurology", "musculoskeletal"]
    )
    parser.add_argument("--topic", default=None, help="Cible un seul thème (ex. pppd, horizontal_bppv)")
    parser.add_argument("--strategy", default="gap-first", choices=["gap-first", "all"])
    parser.add_argument("--max-per-query", type=int, default=20)
    args = parser.parse_args()

    report = asyncio.run(
        run_enrichment(
            args.specialty, topic=args.topic, strategy=args.strategy, max_per_query=args.max_per_query
        )
    )
    print_report(report)


if __name__ == "__main__":
    main()
