import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * CSP à nonce par requête (approche documentée par Next.js pour l'App
 * Router) : plutôt que d'autoriser 'unsafe-inline' pour les scripts de
 * bootstrap de Next.js, on génère un nonce unique par requête et on l'exige
 * explicitement — voir app/layout.tsx pour la lecture côté serveur.
 *
 * Fichier nommé `middleware.ts` (plutôt que le nouveau `proxy.ts` de
 * Next.js 16) pour rester compatible avec l'adaptateur Next.js de Netlify,
 * qui ne reconnaît pas encore forcément la nouvelle convention.
 */
export function middleware(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  // React/Next.js utilisent eval() en développement uniquement (stack traces
  // du hot-reload) — jamais en production, voir avertissement React lui-même.
  const devEval = process.env.NODE_ENV === "production" ? "" : " 'unsafe-eval'";
  const csp = `
    default-src 'self';
    script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${devEval};
    style-src 'self' 'unsafe-inline';
    img-src 'self' data:;
    font-src 'self';
    connect-src 'self' ${apiUrl};
    object-src 'none';
    base-uri 'self';
    form-action 'self';
    frame-ancestors 'none';
  `
    .replace(/\s{2,}/g, " ")
    .trim();

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
      missing: [{ type: "header", key: "next-router-prefetch" }],
    },
  ],
};
