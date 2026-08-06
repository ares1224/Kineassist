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
  onChunk: (text: string) => void;
  onRevised: (content: string) => void;
  onDone: (meta: { message_id: string; documentation_level: string | null; citations: unknown[] }) => void;
  onBlocked: (info: { message: string; categories: string[] }) => void;
  onError: (message: string) => void;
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

  if (!res.ok || !res.body) {
    let message = `Erreur ${res.status}`;
    try {
      const body = await res.json();
      message = body?.detail ?? message;
    } catch {
      // ignore
    }
    handlers.onError(message);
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

      if (eventName === "chunk") handlers.onChunk(data.text);
      else if (eventName === "revised") handlers.onRevised(data.content);
      else if (eventName === "done") handlers.onDone(data);
    }
  }
}
