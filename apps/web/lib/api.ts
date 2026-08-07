const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const isMutating = ["POST", "PUT", "PATCH", "DELETE"].includes(
    (options.method ?? "GET").toUpperCase()
  );
  const headers = new Headers(options.headers);
  if (isMutating) {
    headers.set("x-kineassist-client", "1");
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let detail: unknown;
    try {
      detail = await res.json();
    } catch {
      detail = null;
    }
    const message =
      (detail && typeof detail === "object" && "detail" in detail
        ? String((detail as { detail: unknown }).detail)
        : null) ?? `Erreur ${res.status}`;
    throw new ApiError(res.status, message, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: body ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  postForm: <T>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form }),
};

export interface StreamHandlers {
  /** Statut de progression avant tout texte ("retrieving" | "generating").
   * `messageId` est déjà connu dès ce premier événement (section 27/28). */
  onStatus: (status: string, messageId: string) => void;
  onToken: (text: string) => void;
  onRevised: (content: string) => void;
  onCitations: (citations: unknown[]) => void;
  onCompleted: (meta: { message_id: string; documentation_level: string | null }) => void;
  onBlocked: (info: { message: string; categories: string[] }) => void;
  /** Erreur explicite renvoyée par le serveur (event "error"), distincte
   * d'une simple coupure réseau (voir `onNetworkError`) — le serveur a
   * identifié l'échec et a marqué le message `failed` en base. */
  onServerError: (info: { message_id: string; retryable: boolean }) => void;
  /** Échec de la requête elle-même (réseau, 4xx/5xx avant tout event SSE). */
  onNetworkError: (message: string) => void;
}

async function _consumeEventStream(res: Response, handlers: StreamHandlers): Promise<void> {
  if (!res.ok || !res.body) {
    let message = `Erreur ${res.status}`;
    try {
      const body = await res.json();
      message = body?.detail ?? message;
    } catch {
      // ignore
    }
    handlers.onNetworkError(message);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const eventMatch = /^event: (.+)$/m.exec(rawEvent);
      const dataMatch = /^data: (.+)$/m.exec(rawEvent);
      const eventName = eventMatch?.[1];
      const rawData = dataMatch?.[1];
      if (!eventName || !rawData) continue;
      const data = JSON.parse(rawData);

      if (eventName === "status") handlers.onStatus(data.status, data.message_id);
      else if (eventName === "token") handlers.onToken(data.content);
      else if (eventName === "revised") handlers.onRevised(data.content);
      else if (eventName === "citations") handlers.onCitations(data.citations ?? []);
      else if (eventName === "completed") handlers.onCompleted(data);
      else if (eventName === "error") handlers.onServerError(data);
    }
  }
}

export async function sendMessageStream(
  conversationId: string,
  content: string,
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_URL}/conversations/${conversationId}/messages`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "x-kineassist-client": "1",
    },
    body: JSON.stringify({ content }),
    signal,
  });

  if (res.status === 422) {
    const body = await res.json();
    if (body?.blocked) {
      handlers.onBlocked({ message: body.message, categories: body.categories ?? [] });
      return;
    }
  }

  await _consumeEventStream(res, handlers);
}

/** Régénère uniquement la réponse d'un message assistant en échec (section
 * 22) — même protocole SSE que `sendMessageStream`, sans créer de nouveau
 * message utilisateur. */
export async function retryMessageStream(
  conversationId: string,
  messageId: string,
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_URL}/conversations/${conversationId}/messages/${messageId}/retry`, {
    method: "POST",
    credentials: "include",
    headers: { "x-kineassist-client": "1" },
    signal,
  });

  await _consumeEventStream(res, handlers);
}

export interface RawMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  documentation_level: string | null;
  citations: unknown[] | null;
  status: "pending" | "generating" | "completed" | "failed";
  created_at: string;
}

/** Filet de sécurité (section 28) : récupère l'état final d'un message
 * précis directement depuis le serveur — utilisé quand le flux SSE a été
 * interrompu ou manqué (la base de données reste la source de vérité). */
export function getMessage(conversationId: string, messageId: string) {
  return api.get<RawMessage>(`/conversations/${conversationId}/messages/${messageId}`);
}
