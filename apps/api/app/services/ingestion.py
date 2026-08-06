"""Pipeline d'ingestion documentaire (section 8) : extraction -> chunking ->
embedding -> stockage. Une source non validée n'est jamais utilisée en
génération (voir `app.rag.retrieval`, filtre `status == VALIDATED`).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.knowledge import DocumentStatus, KnowledgeChunk, KnowledgeDocument, SourcePriorityLevel
from app.models.sources import AcquisitionMethod, OriginSource, SourceProvenance
from app.rag.chunking import chunk_document
from app.rag.embeddings import get_embedding_provider
from app.rag.extraction import extract
from app.sources.pubmed.models import PubMedArticle

settings = get_settings()

_CONTENT_TYPE_BY_EXTENSION = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".html": "text/html",
    ".htm": "text/html",
    ".pdf": "application/pdf",
}


def infer_content_type(filename: str, provided_content_type: str | None) -> str:
    ext = Path(filename).suffix.lower()
    if ext in _CONTENT_TYPE_BY_EXTENSION:
        return _CONTENT_TYPE_BY_EXTENSION[ext]
    if provided_content_type in _CONTENT_TYPE_BY_EXTENSION.values():
        return provided_content_type
    raise ValueError(f"Extension de fichier non supportée : {ext or filename}")


def _save_raw_file(raw_bytes: bytes, filename: str) -> str:
    storage_dir = Path(settings.storage_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4()}_{Path(filename).name}"
    dest = storage_dir / safe_name
    dest.write_bytes(raw_bytes)
    return str(dest)


async def ingest_document(
    db: AsyncSession,
    *,
    source_id: uuid.UUID,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
    metadata: dict,
) -> KnowledgeDocument:
    resolved_content_type = infer_content_type(filename, content_type)
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    extraction = extract(resolved_content_type, raw_bytes)
    raw_storage_path = _save_raw_file(raw_bytes, filename)

    document = KnowledgeDocument(
        source_id=source_id,
        title=metadata.get("title") or filename,
        author=metadata.get("author"),
        specialty=metadata["specialty"],
        anatomical_region=metadata.get("anatomical_region"),
        population=metadata.get("population"),
        pathology=metadata.get("pathology"),
        document_type=metadata.get("document_type"),
        evidence_level=metadata.get("evidence_level", "unknown"),
        publication_date=metadata.get("publication_date"),
        last_reviewed_date=metadata.get("last_reviewed_date"),
        version_label=metadata.get("version_label"),
        language=metadata.get("language", "fr"),
        territory=metadata.get("territory"),
        official_url=metadata.get("official_url"),
        license_note=metadata.get("license_note"),
        checksum=checksum,
        status=DocumentStatus.DRAFT,
        extraction_warning=extraction.warning,
        raw_storage_path=raw_storage_path,
    )
    db.add(document)
    await db.flush()  # obtenir document.id

    chunk_specs = chunk_document(extraction.markdown_text)
    if chunk_specs:
        embedder = get_embedding_provider()
        embeddings = await embedder.embed([c.content for c in chunk_specs])
        for spec, vector in zip(chunk_specs, embeddings, strict=True):
            db.add(
                KnowledgeChunk(
                    document_id=document.id,
                    section_title=spec.section_title,
                    parent_section_title=spec.parent_section_title,
                    page_number=spec.page_number,
                    chunk_index=spec.chunk_index,
                    content=spec.content,
                    token_count=spec.token_count,
                    embedding=vector,
                )
            )

    await db.commit()
    await db.refresh(document)
    return document


async def validate_document(db: AsyncSession, document: KnowledgeDocument, admin_user_id: uuid.UUID) -> None:
    document.status = DocumentStatus.VALIDATED
    document.validated_by_user_id = admin_user_id
    await db.commit()


async def archive_document(db: AsyncSession, document: KnowledgeDocument) -> None:
    document.status = DocumentStatus.ARCHIVED
    await db.commit()


def _study_design_from_publication_types(publication_types: list[str]) -> str | None:
    lowered = {t.lower() for t in publication_types}
    if "meta-analysis" in lowered:
        return "Méta-analyse"
    if "systematic review" in lowered:
        return "Revue systématique"
    if "randomized controlled trial" in lowered:
        return "Essai contrôlé randomisé"
    if "observational study" in lowered:
        return "Étude observationnelle"
    if "case reports" in lowered:
        return "Étude de cas"
    return None


def _source_priority_from_article(article: PubMedArticle) -> SourcePriorityLevel:
    if article.is_review_or_meta_analysis:
        return SourcePriorityLevel.B_EVIDENCE_SYNTHESIS
    return SourcePriorityLevel.D_INDIVIDUAL_STUDY


async def ingest_pubmed_article(
    db: AsyncSession,
    *,
    source_id: uuid.UUID,
    article: PubMedArticle,
    specialty: str,
    anatomical_region: str | None = None,
    population: str | None = None,
    pathology: str | None = None,
) -> KnowledgeDocument:
    """Importe un article PubMed comme document candidat (section 3, 8).

    Seul le résumé (abstract) est indexé — jamais le texte intégral, dont
    les droits ne sont pas vérifiés à ce stade (section 30). Le document est
    créé au statut `clinical_review` : il reste inutilisable en génération
    (voir `app.rag.retrieval`) tant qu'un administrateur ne l'a pas validé
    explicitement via `validate_document`.
    """
    markdown_parts = [f"# {article.title}"]
    if article.abstract:
        markdown_parts.append(article.abstract)
    else:
        markdown_parts.append(
            "(Résumé non disponible — seules les métadonnées bibliographiques ont pu être "
            "importées automatiquement ; le texte intégral n'a pas été récupéré.)"
        )
    markdown_text = "\n\n".join(markdown_parts)
    checksum = hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()

    document = KnowledgeDocument(
        source_id=source_id,
        title=article.title,
        author=", ".join(article.authors[:3]) + (" et al." if len(article.authors) > 3 else "")
        if article.authors
        else None,
        specialty=specialty,
        anatomical_region=anatomical_region,
        population=population,
        pathology=pathology,
        document_type="article scientifique",
        evidence_level="unknown",
        publication_date=article.publication_date,
        language=article.language or "en",
        official_url=article.pubmed_url,
        license_note="Résumé PubMed uniquement — texte intégral non récupéré (droits non vérifiés).",
        checksum=checksum,
        doi=article.doi,
        pmid=article.pmid,
        publication_type=", ".join(article.publication_types) or None,
        study_design=_study_design_from_publication_types(article.publication_types),
        source_priority=_source_priority_from_article(article),
        is_retracted=article.is_retracted,
        status=DocumentStatus.RETRACTED if article.is_retracted else DocumentStatus.CLINICAL_REVIEW,
        extraction_warning=(
            None
            if article.abstract
            else "Résumé indisponible via PubMed : seules les métadonnées ont été importées."
        ),
    )
    db.add(document)
    await db.flush()

    db.add(
        SourceProvenance(
            document_id=document.id,
            origin_source=OriginSource.PUBMED,
            origin_url=article.pubmed_url,
            canonical_url=f"https://doi.org/{article.doi}" if article.doi else article.pubmed_url,
            domain="pubmed.ncbi.nlm.nih.gov",
            acquisition_method=AcquisitionMethod.API_FETCH,
            acquired_at=datetime.now(timezone.utc),
            confidence_level=_source_priority_from_article(article),
        )
    )

    if not article.is_retracted:
        chunk_specs = chunk_document(markdown_text)
        if chunk_specs:
            embedder = get_embedding_provider()
            embeddings = await embedder.embed([c.content for c in chunk_specs])
            for spec, vector in zip(chunk_specs, embeddings, strict=True):
                db.add(
                    KnowledgeChunk(
                        document_id=document.id,
                        section_title=spec.section_title,
                        parent_section_title=spec.parent_section_title,
                        page_number=spec.page_number,
                        chunk_index=spec.chunk_index,
                        content=spec.content,
                        token_count=spec.token_count,
                        embedding=vector,
                    )
                )

    await db.commit()
    await db.refresh(document)
    return document


async def supersede_document(
    db: AsyncSession, old_document: KnowledgeDocument, new_document: KnowledgeDocument
) -> None:
    """Remplace une ancienne recommandation par une nouvelle sans supprimer
    l'historique de version (section 20) : l'ancien document est archivé,
    jamais supprimé, et reste consultable.
    """
    new_document.supersedes_document_id = old_document.id
    old_document.status = DocumentStatus.ARCHIVED
    await db.commit()
