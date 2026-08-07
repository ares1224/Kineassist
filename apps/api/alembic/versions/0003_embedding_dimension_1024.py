"""widen knowledge_chunks.embedding to 1024 dimensions (real embedding provider)

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-07

"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NEW_DIM = 1024


def upgrade() -> None:
    # Les vecteurs existants ont été produits par le fournisseur mock
    # (384 dimensions, sans sémantique réelle) : ils sont sans valeur avec
    # un nouveau fournisseur et une nouvelle dimension — on les vide avant
    # de changer le type de colonne (un ALTER TYPE direct échouerait de
    # toute façon sur un changement de dimension). Un ré-embedding des
    # documents déjà validés est nécessaire après cette migration (voir
    # scripts/reembed_chunks.py).
    op.execute("UPDATE knowledge_chunks SET embedding = NULL")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_ivfflat")
    op.execute(f"ALTER TABLE knowledge_chunks ALTER COLUMN embedding TYPE vector({NEW_DIM})")
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_ivfflat ON knowledge_chunks "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )


def downgrade() -> None:
    op.execute("UPDATE knowledge_chunks SET embedding = NULL")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_ivfflat")
    op.execute("ALTER TABLE knowledge_chunks ALTER COLUMN embedding TYPE vector(384)")
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_ivfflat ON knowledge_chunks "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )
