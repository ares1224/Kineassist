from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.core.logging import log_event
from app.core.middleware import CSRFHeaderMiddleware, SecurityHeadersMiddleware
from app.core.rate_limit import limiter
from app.routers import (
    admin_documents,
    admin_sources,
    admin_users,
    auth,
    conversations,
    feedback,
    health,
)

settings = get_settings()

app = FastAPI(
    title="KinéAssist API",
    description=(
        "API de KinéAssist — assistant de raisonnement clinique pour "
        "masseurs-kinésithérapeutes. Aide à la décision, ne remplace jamais "
        "le jugement clinique, l'examen physique, le médecin ou les urgences."
    ),
    version="0.1.0",
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Trop de requêtes, merci de réessayer dans un instant."},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Ne jamais faire écho au contenu brut potentiellement clinique dans les logs.
    log_event("validation_error", path=request.url.path)
    return JSONResponse(status_code=422, content={"detail": "Requête invalide."})


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "x-kineassist-client"],
)
app.add_middleware(CSRFHeaderMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(SlowAPIMiddleware)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(feedback.router)
app.include_router(admin_users.router)
app.include_router(admin_documents.router)
app.include_router(admin_documents.sources_router)
app.include_router(admin_sources.router)
app.include_router(admin_sources.domains_router)
