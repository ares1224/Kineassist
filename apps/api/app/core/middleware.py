"""Middlewares de sécurité applicative (section 17).

- En-têtes de sécurité (CSP, X-Frame-Options, etc.) sur chaque réponse.
- Défense CSRF légère : les requêtes de mutation authentifiées par cookie
  doivent porter un en-tête personnalisé que seul du JavaScript same-origin
  peut poser (les formulaires HTML cross-site ne le peuvent pas), en
  complément du cookie `SameSite=Lax`.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

CSRF_EXEMPT_PATHS = {"/auth/login", "/auth/register", "/auth/refresh", "/health"}
CSRF_HEADER = "x-kineassist-client"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
            "img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'"
        )
        return response


class CSRFHeaderMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path not in CSRF_EXEMPT_PATHS:
            if request.headers.get(CSRF_HEADER) is None:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "En-tête anti-CSRF manquant"},
                )
        return await call_next(request)
