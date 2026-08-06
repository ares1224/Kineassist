import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MessageBubble } from "@/components/message-bubble";
import type { Message } from "@/lib/types";

describe("MessageBubble", () => {
  it("renders assistant markdown content and documentation level", () => {
    const message: Message = {
      id: "1",
      role: "assistant",
      content: "La rééducation active est recommandée [1].",
      documentation_level: "solid",
      citations: [
        {
          ref: 1,
          document_id: "doc-1",
          document_title: "Recommandation Épaule",
          organization: "HAS",
          year: 2022,
          section: "Prise en charge",
          page: 12,
          excerpt: "Extrait de la recommandation.",
          official_url: null,
        },
      ],
      created_at: new Date().toISOString(),
    };

    const onOpenCitation = vi.fn();
    render(<MessageBubble message={message} onOpenCitation={onOpenCitation} />);

    expect(screen.getByText(/Documentation solide/i)).toBeInTheDocument();

    const citationButton = screen.getByRole("button", { name: /Voir la source 1/i });
    fireEvent.click(citationButton);
    expect(onOpenCitation).toHaveBeenCalledWith(
      expect.objectContaining({ document_title: "Recommandation Épaule" })
    );
  });

  it("renders user messages without a documentation badge", () => {
    const message: Message = {
      id: "2",
      role: "user",
      content: "Douleur au genou depuis deux jours.",
      documentation_level: null,
      citations: null,
      created_at: new Date().toISOString(),
    };

    render(<MessageBubble message={message} onOpenCitation={vi.fn()} />);
    expect(screen.queryByText(/Documentation/i)).not.toBeInTheDocument();
  });
});
