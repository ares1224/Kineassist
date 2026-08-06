"""Données de démonstration fictives (section 23).

Crée : un compte administrateur, un compte kinésithérapeute déjà approuvé,
une source documentaire, un document validé et ses chunks indexés — le tout
avec un contenu clinique fictif et non identifiant, uniquement à des fins
de démonstration/test.

Usage (depuis apps/api, avec DATABASE_URL pointant vers une base migrée) :
    python -m scripts.seed_demo
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import AsyncSessionLocal
from app.models.knowledge import DocumentStatus, EvidenceLevel, KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.models.user import User, UserRole
from app.rag.chunking import chunk_document
from app.rag.embeddings import get_embedding_provider

DEMO_DOCUMENT_MARKDOWN = """# Tendinopathie de la coiffe des rotateurs

## Présentation clinique

La tendinopathie de la coiffe des rotateurs se manifeste typiquement par une douleur
antérieure ou latérale de l'épaule, aggravée par l'élévation du bras et les mouvements
au-dessus de la tête. La douleur peut être présente la nuit, notamment en décubitus sur
le côté atteint.

## Éléments en faveur

Les éléments suivants orientent vers une origine tendineuse plutôt qu'une atteinte
articulaire gléno-humérale : douleur reproduite par les manœuvres de conflit sous-acromial,
faiblesse relative en rotation externe ou en abduction contre résistance, absence de
limitation majeure des amplitudes passives.

## Drapeaux rouges à rechercher

Une douleur d'épaule d'apparition brutale associée à une incapacité complète et immédiate
à lever le bras doit faire évoquer une rupture transfixiante ou une pathologie plus grave et
justifie un avis médical avant la poursuite de la rééducation. De même, une fièvre associée,
une altération de l'état général ou un contexte oncologique connu justifient une réorientation
médicale prioritaire.

## Prise en charge kinésithérapique

La littérature disponible soutient une prise en charge active précoce, centrée sur le
renforcement progressif de la coiffe des rotateurs et des stabilisateurs scapulaires, associée
à de l'éducation du patient sur la gestion de la charge. Les manipulations à haute vélocité
ne sont pas recommandées en première intention sans exclusion préalable des contre-indications.
"""


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == "admin.demo@example.com"))
        ).scalar_one_or_none()
        if admin is None:
            admin = User(
                email="admin.demo@example.com",
                hashed_password=hash_password("admindemodemo1"),
                display_name="Admin Démo",
                role=UserRole.ADMIN,
                is_active=True,
                is_approved=True,
            )
            db.add(admin)

        kine = (
            await db.execute(select(User).where(User.email == "kine.demo@example.com"))
        ).scalar_one_or_none()
        if kine is None:
            kine = User(
                email="kine.demo@example.com",
                hashed_password=hash_password("demodemodemo1"),
                display_name="Kiné Démo",
                role=UserRole.KINE,
                is_active=True,
                is_approved=True,
            )
            db.add(kine)

        await db.flush()

        source = (
            await db.execute(select(KnowledgeSource).where(KnowledgeSource.name == "Société savante (démo)"))
        ).scalar_one_or_none()
        if source is None:
            source = KnowledgeSource(
                name="Société savante (démo)",
                organization_type="démonstration",
                country_or_jurisdiction="France",
                website="https://example.org",
            )
            db.add(source)
            await db.flush()

        existing_doc = (
            await db.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.title == "Tendinopathie de la coiffe des rotateurs (démo)"
                )
            )
        ).scalar_one_or_none()

        if existing_doc is None:
            import hashlib

            document = KnowledgeDocument(
                source_id=source.id,
                title="Tendinopathie de la coiffe des rotateurs (démo)",
                author="Comité éditorial de démonstration",
                specialty="musculosquelettique",
                anatomical_region="epaule",
                population="adulte",
                pathology="tendinopathie_coiffe_rotateurs",
                document_type="recommandation",
                evidence_level=EvidenceLevel.MODERATE,
                language="fr",
                territory="France",
                official_url="https://example.org/recommandation-epaule",
                license_note="Contenu fictif de démonstration",
                checksum=hashlib.sha256(DEMO_DOCUMENT_MARKDOWN.encode()).hexdigest(),
                status=DocumentStatus.VALIDATED,
                validated_by_user_id=admin.id,
            )
            db.add(document)
            await db.flush()

            chunk_specs = chunk_document(DEMO_DOCUMENT_MARKDOWN)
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
        print("Données de démonstration créées :")
        print("  admin : admin.demo@example.com / admindemodemo1")
        print("  kiné  : kine.demo@example.com / demodemodemo1")


if __name__ == "__main__":
    asyncio.run(seed())
