"""Audit chunk-level, lecture seule (section 21 du cahier des charges
« provenance/versioning/chunks »).

Usage :
    python -m app.knowledge.audit_chunks [--specialty vestibular]

Ne modifie rien. Calcule les empreintes à la volée pour les chunks
importés avant l'ajout de `content_hash`/`normalized_content_hash`
(section 18) plutôt que de dépendre d'un backfill préalable — le backfill
réel de ces colonnes se fait par `app.knowledge.clean_chunks`, qui lui
écrit en base (voir sa docstring pour le pourquoi de cette répartition).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import engine
from app.knowledge.chunk_hashing import compute_content_hash, compute_normalized_hash
from app.knowledge.chunk_quality import score_chunk
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument

_LOW_QUALITY_THRESHOLD = 0.3
_BOILERPLATE_MAX_WORDS = 40
_BOILERPLATE_MIN_DOCUMENTS = 3


@dataclass
class ChunkAuditReport:
    total_chunks: int = 0
    exact_duplicates: int = 0
    near_duplicates: int = 0
    likely_boilerplate: int = 0
    low_quality: int = 0
    potentially_removable_chunk_ids: set = field(default_factory=set)
    boilerplate_examples: list[tuple[str, int]] = field(default_factory=list)


async def audit_chunks(specialty: str | None = None) -> ChunkAuditReport:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    report = ChunkAuditReport()

    async with session_maker() as db:
        stmt = select(KnowledgeChunk, KnowledgeDocument.id, KnowledgeDocument.source_id).join(
            KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id
        )
        if specialty:
            stmt = stmt.where(KnowledgeDocument.specialty == specialty)
        rows = (await db.execute(stmt)).all()
        report.total_chunks = len(rows)

        by_doc_exact: dict = defaultdict(list)  # (document_id, content_hash) -> [chunk_id]
        by_doc_normalized: dict = defaultdict(list)  # (document_id, normalized_hash) -> [(chunk_id, content_hash)]
        by_exact_hash_docs: dict = defaultdict(set)  # content_hash -> {document_id}
        by_exact_hash_chunks: dict = defaultdict(list)  # content_hash -> [chunk_id]

        for chunk, document_id, _source_id in rows:
            content_hash = chunk.content_hash or compute_content_hash(chunk.content)
            normalized_hash = chunk.normalized_content_hash or compute_normalized_hash(chunk.content)

            by_doc_exact[(document_id, content_hash)].append(chunk.id)
            by_doc_normalized[(document_id, normalized_hash)].append((chunk.id, content_hash))

            word_count = len(chunk.content.split())
            if word_count <= _BOILERPLATE_MAX_WORDS:
                by_exact_hash_docs[content_hash].add(document_id)
                by_exact_hash_chunks[content_hash].append(chunk.id)

            quality = chunk.chunk_quality_score if chunk.chunk_quality_score is not None else score_chunk(chunk.content)
            if quality < _LOW_QUALITY_THRESHOLD:
                report.low_quality += 1
                report.potentially_removable_chunk_ids.add(chunk.id)

        for (_doc_id, _hash), chunk_ids in by_doc_exact.items():
            if len(chunk_ids) > 1:
                report.exact_duplicates += len(chunk_ids) - 1
                report.potentially_removable_chunk_ids.update(chunk_ids[1:])

        for (_doc_id, _nhash), pairs in by_doc_normalized.items():
            distinct_exact_hashes = {h for _cid, h in pairs}
            if len(pairs) > 1 and len(distinct_exact_hashes) > 1:
                # même contenu normalisé, mais pas exactement le même texte
                # brut : quasi-doublon (espace/casse/numéro de page qui diffère).
                report.near_duplicates += len(pairs) - 1
                report.potentially_removable_chunk_ids.update(cid for cid, _h in pairs[1:])

        for content_hash, doc_ids in by_exact_hash_docs.items():
            if len(doc_ids) >= _BOILERPLATE_MIN_DOCUMENTS:
                chunk_ids = by_exact_hash_chunks[content_hash]
                report.likely_boilerplate += len(chunk_ids)
                report.potentially_removable_chunk_ids.update(chunk_ids)
                if len(report.boilerplate_examples) < 10:
                    report.boilerplate_examples.append((content_hash[:12], len(doc_ids)))

    return report


def print_report(report: ChunkAuditReport, specialty: str | None) -> None:
    scope = specialty or "toutes spécialités"
    print(f"Audit chunk-level — {scope} (lecture seule, rien n'est modifié)\n")
    print(f"Total chunks : {report.total_chunks}")
    print(f"Doublons exacts (même document) : {report.exact_duplicates}")
    print(f"Quasi-doublons (même document, contenu normalisé identique) : {report.near_duplicates}")
    print(
        f"Probables headers/footers/boilerplate (chunk court répété sur "
        f">= {_BOILERPLATE_MIN_DOCUMENTS} documents distincts) : {report.likely_boilerplate}"
    )
    print(f"Chunks de faible qualité (score < {_LOW_QUALITY_THRESHOLD}) : {report.low_quality}")
    print(f"\nEmbeddings potentiellement évitables (union des catégories ci-dessus) : "
          f"{len(report.potentially_removable_chunk_ids)}")
    if report.boilerplate_examples:
        print("\nExemples de boilerplate détecté (empreinte tronquée, nb documents) :")
        for h, n in report.boilerplate_examples:
            print(f"  {h}... — {n} documents")
    print(
        "\nAucune suppression ni désactivation ici — voir "
        "`python -m app.knowledge.clean_chunks --dry-run` pour la suite."
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Audit chunk-level (lecture seule)")
    parser.add_argument("--specialty", default=None)
    args = parser.parse_args()

    report = asyncio.run(audit_chunks(args.specialty))
    print_report(report, args.specialty)


if __name__ == "__main__":
    main()
