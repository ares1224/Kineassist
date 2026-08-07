import { afterEach, describe, expect, it, vi } from "vitest";

import { retryMessageStream, sendMessageStream, type StreamHandlers } from "@/lib/api";

function sseStream(events: { event: string; data: unknown }[]): Response {
  const encoder = new TextEncoder();
  const body = events
    .map((e) => `event: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`)
    .join("");

  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(body));
      controller.close();
    },
  });

  return new Response(stream, { status: 200 });
}

function makeHandlers() {
  return {
    onStatus: vi.fn(),
    onToken: vi.fn(),
    onRevised: vi.fn(),
    onCitations: vi.fn(),
    onCompleted: vi.fn(),
    onBlocked: vi.fn(),
    onServerError: vi.fn(),
    onNetworkError: vi.fn(),
  } satisfies StreamHandlers;
}

describe("sendMessageStream", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("dispatches status, token, revised, citations and completed callbacks in order", async () => {
    const response = sseStream([
      { event: "status", data: { status: "retrieving", message_id: "abc" } },
      { event: "status", data: { status: "generating", message_id: "abc" } },
      { event: "token", data: { content: "Bonjour", message_id: "abc" } },
      { event: "token", data: { content: " kiné", message_id: "abc" } },
      { event: "revised", data: { content: "Contenu révisé", message_id: "abc" } },
      { event: "citations", data: { citations: [{ ref: 1 }], message_id: "abc" } },
      { event: "completed", data: { message_id: "abc", documentation_level: "solid" } },
    ]);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const handlers = makeHandlers();
    await sendMessageStream("conv-1", "Douleur au genou", handlers);

    expect(handlers.onStatus).toHaveBeenNthCalledWith(1, "retrieving", "abc");
    expect(handlers.onStatus).toHaveBeenNthCalledWith(2, "generating", "abc");
    expect(handlers.onToken).toHaveBeenNthCalledWith(1, "Bonjour");
    expect(handlers.onToken).toHaveBeenNthCalledWith(2, " kiné");
    expect(handlers.onRevised).toHaveBeenCalledWith("Contenu révisé");
    expect(handlers.onCitations).toHaveBeenCalledWith([{ ref: 1 }]);
    expect(handlers.onCompleted).toHaveBeenCalledWith({
      message_id: "abc",
      documentation_level: "solid",
    });
    expect(handlers.onBlocked).not.toHaveBeenCalled();
    expect(handlers.onServerError).not.toHaveBeenCalled();
    expect(handlers.onNetworkError).not.toHaveBeenCalled();
  });

  it("calls onBlocked and skips streaming when the API returns 422", async () => {
    const response = new Response(
      JSON.stringify({ blocked: true, message: "Reformulez.", categories: ["nom"] }),
      { status: 422 }
    );
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const handlers = makeHandlers();
    await sendMessageStream("conv-1", "M. Dupont a mal au dos", handlers);

    expect(handlers.onBlocked).toHaveBeenCalledWith({ message: "Reformulez.", categories: ["nom"] });
    expect(handlers.onToken).not.toHaveBeenCalled();
  });

  it("calls onServerError when the server emits an error event (message stays failed, not silently dropped)", async () => {
    const response = sseStream([
      { event: "status", data: { status: "generating", message_id: "abc" } },
      { event: "error", data: { message_id: "abc", retryable: true } },
    ]);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const handlers = makeHandlers();
    await sendMessageStream("conv-1", "Douleur au genou", handlers);

    expect(handlers.onServerError).toHaveBeenCalledWith({ message_id: "abc", retryable: true });
    expect(handlers.onCompleted).not.toHaveBeenCalled();
  });

  it("calls onNetworkError when the request itself fails (not a 422 block)", async () => {
    const response = new Response(JSON.stringify({ detail: "Erreur serveur" }), { status: 500 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const handlers = makeHandlers();
    await sendMessageStream("conv-1", "Douleur au genou", handlers);

    expect(handlers.onNetworkError).toHaveBeenCalledWith("Erreur serveur");
  });
});

describe("retryMessageStream", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("posts to the retry endpoint and dispatches the same event protocol", async () => {
    const response = sseStream([
      { event: "status", data: { status: "generating", message_id: "abc" } },
      { event: "token", data: { content: "Réessai", message_id: "abc" } },
      { event: "completed", data: { message_id: "abc", documentation_level: "solid" } },
    ]);
    const fetchMock = vi.fn().mockResolvedValue(response);
    vi.stubGlobal("fetch", fetchMock);

    const handlers = makeHandlers();
    await retryMessageStream("conv-1", "abc", handlers);

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/conversations/conv-1/messages/abc/retry"),
      expect.objectContaining({ method: "POST" })
    );
    expect(handlers.onToken).toHaveBeenCalledWith("Réessai");
    expect(handlers.onCompleted).toHaveBeenCalledWith({
      message_id: "abc",
      documentation_level: "solid",
    });
  });
});
