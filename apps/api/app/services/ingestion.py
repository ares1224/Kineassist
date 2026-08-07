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
from app.models.knowledge import (
    DocumentStatus,
    EvidenceLevel,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
    SourcePriorityLevel,
)
from app.models.sources import AcquisitionMethod, ExternalReferenceType, OriginSource, SourceProvenance
from app.rag.chunking import chunk_document
from app.rag.embeddings import get_embedding_provider
from app.rag.extraction import extract
from app.knowledge.chunk_hashing import compute_content_hash, compute_normalized_hash
from app.services.dedup import register_external_reference
from app.services.metadata_provenance import record_field_provenance
from app.sources.europe_pmc.models import EuropePmcArticle
from app.sources.pubmed.models import PubMedArticle
from app.taxonomy.vestibular import VestibularMetadata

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
        embeddings = await embedder.embed([c.content for c in chunk_specs], input_type="document")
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
                    content_hash=compute_content_hash(spec.content),
                    normalized_content_hash=compute_normalized_hash(spec.content),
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


async def reject_document(db: AsyncSession, document: KnowledgeDocument) -> None:
    document.status = DocumentStatus.REJECTED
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


def _evidence_level_from_publication_types(publication_types: list[str]) -> EvidenceLevel:
    """Dérive un niveau de preuve grossier depuis les types de publication
    PubMed/Europe PMC déjà connus — jamais inventé, jamais déduit du LLM
    (section 22) : ne fait que reformuler une information déjà fournie par
    la source (guideline/RCT/revue systématique...). Reste `UNKNOWN` quand
    le type de publication ne permet aucune inférence fiable (ex. simple
    "Journal Article" sans plus de précision).
    """
    lowered = {t.lower() for t in publication_types}
    high_evidence_markers = {
        "meta-analysis",
        "systematic review",
        "randomized controlled trial",
        "guideline",
        "practice guideline",
    }
    if lowered & high_evidence_markers:
        return EvidenceLevel.HIGH
    if "observational study" in lowered or "multicenter study" in lowered:
        return EvidenceLevel.MODERATE
    if "case reports" in lowered:
        return EvidenceLevel.LOW
    return EvidenceLevel.UNKNOWN


async def ingest_pubmed_article(
    db: AsyncSession,
    *,
    source_id: uuid.UUID,
    article: PubMedArticle,
    specialty: str,
    anatomical_region: str | None = None,
    population: str | None = None,
    pathology: str | None = None,
    subspecialty: str | None = None,
    vestibular_priority: bool = False,
    discovery_source: str | None = None,
    vestibular_metadata: VestibularMetadata | None = None,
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
        evidence_level=_evidence_level_from_publication_types(article.publication_types),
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
        subspecialty=subspecialty,
        vestibular_priority=vestibular_priority,
        mesh_terms=article.mesh_terms or None,
        discovery_source=discovery_source,
        full_text_available=False,
        open_access=False,
        vestibular_category=vestibular_metadata.vestibular_category if vestibular_metadata else None,
        peripheral_or_central=vestibular_metadata.peripheral_or_central if vestibular_metadata else None,
        affected_canal=vestibular_metadata.affected_canal if vestibular_metadata else None,
        bppv_mechanism=vestibular_metadata.bppv_mechanism if vestibular_metadata else None,
        red_flag_category=vestibular_metadata.red_flag_category if vestibular_metadata else None,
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
    await register_external_reference(
        db, document_id=document.id, source_type=ExternalReferenceType.PUBMED,
        external_id=article.pmid, url=article.pubmed_url,
    )

    await record_field_provenance(
        db, document_id=document.id, field_name="pmid", field_value=article.pmid,
        source_provider=OriginSource.PUBMED, source_url=article.pubmed_url,
    )
    if article.doi:
        await record_field_provenance(
            db, document_id=document.id, field_name="doi", field_value=article.doi,
            source_provider=OriginSource.PUBMED, source_url=article.pubmed_url,
        )
    await record_field_provenance(
        db, document_id=document.id, field_name="title", field_value=article.title,
        source_provider=OriginSource.PUBMED, source_url=article.pubmed_url,
    )
    if article.publication_date:
        await record_field_provenance(
            db, document_id=document.id, field_name="publication_date",
            field_value=article.publication_date.isoformat(),
            source_provider=OriginSource.PUBMED, source_url=article.pubmed_url,
        )
    if article.publication_types:
        await record_field_provenance(
            db, document_id=document.id, field_name="publication_type",
            field_value=", ".join(article.publication_types),
            source_provider=OriginSource.PUBMED, source_url=article.pubmed_url,
        )

    if not article.is_retracted:
        chunk_specs = chunk_document(markdown_text)
        if chunk_specs:
            embedder = get_embedding_provider()
            embeddings = await embedder.embed([c.content for c in chunk_specs], input_type="document")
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
                        content_hash=compute_content_hash(spec.content),
                        normalized_content_hash=compute_normalized_hash(spec.content),
                    )
                )

    await db.commit()
    await db.refresh(document)
    return document


async def ingest_europe_pmc_article(
    db: AsyncSession,
    *,
    source_id: uuid.UUID,
    article: EuropePmcArticle,
    specialty: str,
    subspecialty: str | None = None,
    vestibular_priority: bool = False,
    discovery_source: str | None = None,
    vestibular_metadata: VestibularMetadata | None = None,
) -> KnowledgeDocument:
    """Importe un résultat Europe PMC comme document candidat (section 8).

    Même politique que `ingest_pubmed_article` : seul le résumé est indexé,
    jamais le texte intégral même si `article.full_text_url` existe — sa
    licence de réutilisation n'est pas vérifiée à ce stade (section 6). Le
    document est créé au statut `clinical_review`, jamais directement
    utilisable en génération tant qu'un administrateur ne l'a pas validé.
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

    source_priority = (
        SourcePriorityLevel.B_EVIDENCE_SYNTHESIS
        if article.is_review_or_meta_analysis
        else SourcePriorityLevel.D_INDIVIDUAL_STUDY
    )

    document = KnowledgeDocument(
        source_id=source_id,
        title=article.title,
        author=", ".join(article.authors[:3]) + (" et al." if len(article.authors) > 3 else "")
        if article.authors
        else None,
        specialty=specialty,
        document_type="article scientifique",
        evidence_level=_evidence_level_from_publication_types(article.publication_types),
        publication_date=None,
        language="en",
        official_url=article.europepmc_url,
        license_note=(
            f"Résumé Europe PMC uniquement (licence : {article.licence}) — texte intégral non "
            "récupéré (droits non vérifiés)."
            if article.licence
            else "Résumé Europe PMC uniquement — texte intégral non récupéré (droits non vérifiés)."
        ),
        checksum=checksum,
        doi=article.doi,
        pmid=article.pmid,
        pmcid=article.pmcid,
        publication_type=", ".join(article.publication_types) or None,
        study_design=_study_design_from_publication_types(article.publication_types),
        source_priority=source_priority,
        status=DocumentStatus.CLINICAL_REVIEW,
        extraction_warning=(
            None
            if article.abstract
            else "Résumé indisponible via Europe PMC : seules les métadonnées ont été importées."
        ),
        subspecialty=subspecialty,
        vestibular_priority=vestibular_priority,
        mesh_terms=article.mesh_terms or None,
        discovery_source=discovery_source,
        full_text_available=False,
        open_access=article.is_open_access,
        licence=article.licence,
        vestibular_category=vestibular_metadata.vestibular_category if vestibular_metadata else None,
        peripheral_or_central=vestibular_metadata.peripheral_or_central if vestibular_metadata else None,
        affected_canal=vestibular_metadata.affected_canal if vestibular_metadata else None,
        bppv_mechanism=vestibular_metadata.bppv_mechanism if vestibular_metadata else None,
        red_flag_category=vestibular_metadata.red_flag_category if vestibular_metadata else None,
    )
    db.add(document)
    await db.flush()

    db.add(
        SourceProvenance(
            document_id=document.id,
            origin_source=OriginSource.EUROPE_PMC,
            origin_url=article.europepmc_url,
            canonical_url=f"https://doi.org/{article.doi}" if article.doi else article.europepmc_url,
            domain="europepmc.org",
            acquisition_method=AcquisitionMethod.API_FETCH,
            acquired_at=datetime.now(timezone.utc),
            confidence_level=source_priority,
        )
    )
    await register_external_reference(
        db, document_id=document.id, source_type=ExternalReferenceType.EUROPE_PMC,
        external_id=article.source_id, url=article.europepmc_url,
    )
    if article.pmid:
        await register_external_reference(
            db, document_id=document.id, source_type=ExternalReferenceType.PUBMED,
            external_id=article.pmid, url=f"https://pubmed.ncbi.nlm.nih.gov/{article.pmid}/",
        )

    if article.doi:
        await record_field_provenance(
            db, document_id=document.id, field_name="doi", field_value=article.doi,
            source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
        )
    if article.pmid:
        await record_field_provenance(
            db, document_id=document.id, field_name="pmid", field_value=article.pmid,
            source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
        )
    if article.pmcid:
        await record_field_provenance(
            db, document_id=document.id, field_name="pmcid", field_value=article.pmcid,
            source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
        )
    await record_field_provenance(
        db, document_id=document.id, field_name="title", field_value=article.title,
        source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
    )
    if article.licence:
        await record_field_provenance(
            db, document_id=document.id, field_name="license", field_value=article.licence,
            source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
        )
    if article.publication_types:
        await record_field_provenance(
            db, document_id=document.id, field_name="publication_type",
            field_value=", ".join(article.publication_types),
            source_provider=OriginSource.EUROPE_PMC, source_url=article.europepmc_url,
        )

    chunk_specs = chunk_document(markdown_text)
    if chunk_specs:
        embedder = get_embedding_provider()
        embeddings = await embedder.embed([c.content for c in chunk_specs], input_type="document")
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
                    content_hash=compute_content_hash(spec.content),
                    normalized_content_hash=compute_normalized_hash(spec.content),
                )
            )

    await db.commit()
    await db.refresh(document)
    return document


async def ingest_manual_candidate(
    db: AsyncSession,
    *,
    source_id: uuid.UUID,
    title: str,
    authors: list[str],
    specialty: str,
    official_url: str,
    origin_source: OriginSource,
    domain: str,
    doi: str | None = None,
    pmid: str | None = None,
    pedro_id: str | None = None,
    pedro_score: int | None = None,
    dita_id: str | None = None,
    publication_type: str | None = None,
    anatomical_region: str | None = None,
    pathology: str | None = None,
    intervention: str | None = None,
    subspecialty: str | None = None,
    extra_notes: str | None = None,
) -> KnowledgeDocument:
    """Import contrôlé PEDro/DiTA (section 9) : aucun scraping — les champs
    proviennent d'une saisie administrateur à partir de la notice consultée.
    Aucun résumé ni texte intégral n'est disponible pour ce type d'import ;
    seul un chunk minimal (titre + métadonnées structurées déjà vérifiées)
    est indexé, jamais un contenu inventé. Statut `clinical_review` : un
    candidat, jamais validé automatiquement.
    """
    parts = [f"# {title}"]
    if extra_notes:
        parts.append(extra_notes)
    markdown_text = "\n\n".join(parts)
    checksum = hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()

    document = KnowledgeDocument(
        source_id=source_id,
        title=title,
        author=", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "") if authors else None,
        specialty=specialty,
        anatomical_region=anatomical_region,
        pathology=pathology,
        intervention=intervention,
        document_type="notice PEDro" if pedro_id else "notice DiTA" if dita_id else "article scientifique",
        evidence_level="unknown",
        language="en",
        official_url=official_url,
        license_note=(
            "Métadonnées saisies manuellement à partir de la notice consultée — aucun résumé ni "
            "texte intégral récupéré automatiquement (section 9 : import contrôlé, sans scraping)."
        ),
        checksum=checksum,
        doi=doi,
        pmid=pmid,
        pedro_id=pedro_id,
        pedro_score=pedro_score,
        dita_id=dita_id,
        publication_type=publication_type,
        source_priority=SourcePriorityLevel.C_PHYSIOTHERAPY_SPECIALIZED,
        status=DocumentStatus.CLINICAL_REVIEW,
        extraction_warning=(
            "Import manuel contrôlé (PEDro/DiTA) : ni résumé ni texte intégral disponibles, "
            "seules les métadonnées structurées saisies par l'administrateur ont été indexées."
        ),
        subspecialty=subspecialty,
        full_text_available=False,
        open_access=False,
    )
    db.add(document)
    await db.flush()

    db.add(
        SourceProvenance(
            document_id=document.id,
            origin_source=origin_source,
            origin_url=official_url,
            canonical_url=f"https://doi.org/{doi}" if doi else official_url,
            domain=domain,
            acquisition_method=AcquisitionMethod.ADMIN_URL_IMPORT,
            acquired_at=datetime.now(timezone.utc),
            confidence_level=SourcePriorityLevel.C_PHYSIOTHERAPY_SPECIALIZED,
        )
    )
    if pedro_id:
        await register_external_reference(
            db, document_id=document.id, source_type=ExternalReferenceType.PEDRO,
            external_id=pedro_id, url=official_url,
        )
    if dita_id:
        await register_external_reference(
            db, document_id=document.id, source_type=ExternalReferenceType.DITA,
            external_id=dita_id, url=official_url,
        )
    if pmid:
        await register_external_reference(
            db, document_id=document.id, source_type=ExternalReferenceType.PUBMED,
            external_id=pmid, url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        )

    chunk_specs = chunk_document(markdown_text)
    if chunk_specs:
        embedder = get_embedding_provider()
        embeddings = await embedder.embed([c.content for c in chunk_specs], input_type="document")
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
                    content_hash=compute_content_hash(spec.content),
                    normalized_content_hash=compute_normalized_hash(spec.content),
                )
            )

    await db.commit()
    await db.refresh(document)
    return document


async def get_or_create_knowledge_source(
    db: AsyncSession, *, name: str, organization_type: str, website: str | None = None
) -> KnowledgeSource:
    """Résout (ou crée) l'organisme éditeur utilisé comme `source_id` par
    l'acquisition automatisée (`app.source_acquisition.run`) — idempotent
    par nom, pour ne jamais créer deux fois « PubMed/NCBI », etc.
    """
    from sqlalchemy import select

    existing = (
        await db.execute(select(KnowledgeSource).where(KnowledgeSource.name == name))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    source = KnowledgeSource(name=name, organization_type=organization_type, website=website)
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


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
