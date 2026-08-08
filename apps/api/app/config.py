from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    app_name: str = "KineAssist"

    database_url: str = "postgresql+asyncpg://kineassist:kineassist@localhost:5432/kineassist"
    database_url_sync: str = "postgresql+psycopg://kineassist:kineassist@localhost:5432/kineassist"

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = "insecure-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    cookie_secure: bool = False
    cookie_domain: str = "localhost"
    # "lax" en local (même origine). Un déploiement où le frontend et l'API
    # sont sur des domaines différents (ex. Netlify + Render) est un
    # scénario "cross-site" du point de vue du cookie : SameSite doit alors
    # passer à "none" (ce qui impose cookie_secure=true, exigé par les
    # navigateurs). La protection CSRF ne repose alors plus sur SameSite
    # mais sur l'en-tête personnalisé déjà vérifié par CSRFHeaderMiddleware
    # (voir app/core/middleware.py) pour toute requête de mutation.
    cookie_samesite: str = "lax"

    cors_origins: str = "http://localhost:3000"

    llm_provider: str = "mock"
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    llm_model: str = "claude-sonnet-5"

    # Configuration spécifique Groq (moteur conversationnel principal) —
    # jamais codée en dur ailleurs dans le code, toujours lue via ces
    # réglages (section 3 : pas de bascule silencieuse de modèle).
    groq_model: str = "openai/gpt-oss-120b"
    groq_temperature: float = 0.2
    # 2000 : le palier "on_demand" Groq observé pour ce modèle limite à
    # 8000 tokens/MINUTE au total (prompt + complétion, cumulés sur une
    # fenêtre glissante, voir app/llm/groq_provider.py). Le prompt système
    # (section AVS incluse, 2026-08-08) fait ~2450 tokens, plus 3 passages
    # RAG (~500-900 tokens chacun, app/rag/fusion.py) : ~5500-6000 tokens
    # d'entrée typiques, laissant ~2000-2500 tokens de marge réelle. Un
    # budget de 1000 tronquait au milieu d'une réponse structurée à
    # plusieurs sections (observé en direct le 2026-08-08). Ajuster à la
    # hausse seulement après vérification du palier réellement disponible
    # sur le compte Groq configuré (console.groq.com → Settings → Limits).
    groq_max_completion_tokens: int = 2000
    # "low" (pas "high" comme demandé initialement) : testé en conditions
    # réelles (prompt système + 3 passages RAG), openai/gpt-oss-120b avec
    # reasoning_effort=high/medium consomme la totalité du budget de
    # complétion en tokens de raisonnement internes avant de produire le
    # moindre texte visible — la réponse assistant reste alors vide, ce qui
    # est précisément le bug prioritaire à éviter. "low" produit une
    # réponse française complète, citée et correctement vérifiée dans le
    # même budget. Réévaluer seulement avec un budget de tokens plus large
    # (nécessite un palier Groq plus élevé que 8000 TPM).
    groq_reasoning_effort: str = "low"

    embedding_provider: str = "mock"
    embedding_model: str = "mock-embed-v1"
    embedding_dim: int = 384
    voyage_api_key: str = ""

    reranker_provider: str = "mock"

    conversation_retention_days: int = 180

    storage_dir: str = "./storage/uploads"

    rate_limit_per_minute: int = 30

    # Sources externes (section 3/6) — usage administrateur uniquement,
    # jamais pendant une conversation clinique. Une clé NCBI est optionnelle
    # (relève le débit autorisé de 3 à 10 req/s) ; l'email de contact est
    # recommandé par NCBI/Crossref pour un traitement "poli" des requêtes.
    ncbi_api_key: str = ""
    ncbi_contact_email: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
