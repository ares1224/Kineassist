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
