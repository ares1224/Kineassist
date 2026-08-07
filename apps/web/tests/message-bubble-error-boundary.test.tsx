import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// `react-markdown` mocké pour tout ce fichier afin de simuler une erreur de
// rendu (section 35) — un contenu Markdown malformé ne doit jamais rendre
// un message invisible, seulement dégrader vers le texte brut échappé.
vi.mock("react-markdown", () => ({
  default: () => {
    throw new Error("Markdown rendering failure simulée");
  },
}));

const { MessageBubble } = await import("@/components/message-bubble");
type Message = import("@/lib/types").Message;

describe("MessageBubble — filet de sécurité Markdown", () => {
  it("falls back to plain escaped text when Markdown rendering throws, instead of hiding the message", () => {
    const message: Message = {
      id: "1",
      role: "assistant",
      content: "La rééducation active est recommandée [1].",
      documentation_level: "solid",
      citations: null,
      status: "completed",
      created_at: new Date().toISOString(),
    };

    render(<MessageBubble message={message} onOpenCitation={vi.fn()} />);

    // Le texte reste visible malgré l'échec du rendu Markdown.
    expect(screen.getByText(/La rééducation active est recommandée/)).toBeInTheDocument();
  });
});
