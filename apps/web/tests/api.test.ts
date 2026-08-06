import { afterEach, describe, expect, it, vi } from "vitest";

import { sendMessageStream } from "@/lib/api";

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

describe("sendMessageStream", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("dispatches chunk, revised and done callbacks in order", async () => {
    const response = sseStream([
      { event: "chunk", data: { text: "Bonjour" } },
      { event: "chunk", data: { text: " kiné" } },
      { event: "revised", data: { content: "Contenu révisé" } },
      { event: "done", data: { message_id: "abc", documentation_level: "solid", citations: [] } },
    ]);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const onChunk = vi.fn();
    const onRevised = vi.fn();
    const onDone = vi.fn();
    const onBlocked = vi.fn();
    const onError = vi.fn();

    await sendMessageStream("conv-1", "Douleur au genou", {
      onChunk,
      onRevised,
      onDone,
      onBlocked,
      onError,
    });

    expect(onChunk).toHaveBeenNthCalledWith(1, "Bonjour");
    expect(onChunk).toHaveBeenNthCalledWith(2, " kiné");
    expect(onRevised).toHaveBeenCalledWith("Contenu révisé");
    expect(onDone).toHaveBeenCalledWith({
      message_id: "abc",
      documentation_level: "solid",
      citations: [],
    });
    expect(onBlocked).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });

  it("calls onBlocked and skips streaming when the API returns 422", async () => {
    const response = new Response(
      JSON.stringify({ blocked: true, message: "Reformulez.", categories: ["nom"] }),
      { status: 422 }
    );
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const onBlocked = vi.fn();
    await sendMessageStream("conv-1", "M. Dupont a mal au dos", {
      onChunk: vi.fn(),
      onRevised: vi.fn(),
      onDone: vi.fn(),
      onBlocked,
      onError: vi.fn(),
    });

    expect(onBlocked).toHaveBeenCalledWith({ message: "Reformulez.", categories: ["nom"] });
  });
});
