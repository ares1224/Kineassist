"use client";

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { ThumbsDown, ThumbsUp, User as UserIcon } from "lucide-react";
import { useState } from "react";

import { DocumentationLevelBadge } from "@/components/documentation-level-badge";
import { MarkdownErrorBoundary } from "@/components/markdown-error-boundary";
import { remarkCitations } from "@/lib/remark-citations";
import { cn } from "@/lib/utils";
import type { Citation, Message } from "@/lib/types";

interface CitationChipProps {
  ref?: number;
  citations: Citation[] | null;
  onOpen: (citation: Citation) => void;
}

function CitationChip({ ref: refNumber, citations, onOpen }: CitationChipProps) {
  const citation = citations?.find((c) => c.ref === refNumber);
  if (!citation) return <sup>[{refNumber}]</sup>;
  return (
    <button
      type="button"
      onClick={() => onOpen(citation)}
      className="mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-(--color-accent) px-1 align-super text-[10px] font-semibold text-white hover:opacity-80"
      aria-label={`Voir la source ${refNumber} : ${citation.document_title}`}
    >
      {refNumber}
    </button>
  );
}

export function MessageBubble({
  message,
  onOpenCitation,
  onFeedback,
  feedbackGiven,
  onRetry,
  retryDisabled,
}: {
  message: Message;
  onOpenCitation: (citation: Citation) => void;
  onFeedback?: (rating: "positive" | "negative") => void;
  feedbackGiven?: "positive" | "negative" | null;
  /** Présent uniquement pour un message assistant en échec (section 22). */
  onRetry?: () => void;
  retryDisabled?: boolean;
}) {
  const isUser = message.role === "user";
  const [hovered, setHovered] = useState(false);

  return (
    <div
      className={cn("flex gap-3", isUser ? "flex-row-reverse" : "flex-row")}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <div
        className={cn(
          "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
          isUser
            ? "bg-(--color-surface-muted) text-(--color-text-muted)"
            : "bg-(--color-primary) text-(--color-primary-contrast)"
        )}
        aria-hidden="true"
      >
        {isUser ? <UserIcon className="h-4 w-4" /> : "KA"}
      </div>

      <div className={cn("flex max-w-[75ch] flex-col gap-1.5", isUser && "items-end")}>
        <div
          className={cn(
            "rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
            isUser
              ? "bg-(--color-primary) text-(--color-primary-contrast)"
              : "border border-(--color-border) bg-(--color-surface) text-(--color-text)"
          )}
        >
          <div className="markdown-body">
            <MarkdownErrorBoundary fallbackText={message.content}>
              <ReactMarkdown
                remarkPlugins={[remarkGfm, remarkCitations]}
                components={
                  {
                    citation: (props: { ref?: number }) => (
                      <CitationChip ref={props.ref} citations={message.citations} onOpen={onOpenCitation} />
                    ),
                  } as unknown as Components
                }
              >
                {message.content}
              </ReactMarkdown>
            </MarkdownErrorBoundary>
          </div>
        </div>

        {!isUser && message.documentation_level && (
          <div className="flex items-center gap-2 px-1">
            <DocumentationLevelBadge level={message.documentation_level} />
          </div>
        )}

        {!isUser && message.status === "failed" && (
          <div className="flex flex-col gap-1.5 rounded-lg border border-(--color-danger) bg-(--color-danger-bg) px-3 py-2 text-sm text-(--color-danger)">
            <p>La réponse n&apos;a pas pu être générée.</p>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                disabled={retryDisabled}
                className="self-start rounded-md border border-(--color-danger) px-2 py-1 text-xs font-medium hover:bg-(--color-danger) hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
              >
                Réessayer
              </button>
            )}
          </div>
        )}

        {!isUser && onFeedback && (hovered || feedbackGiven) && (
          <div className="flex items-center gap-1 px-1">
            <button
              type="button"
              onClick={() => onFeedback("positive")}
              className={cn(
                "rounded p-1 text-(--color-text-muted) hover:bg-(--color-surface-muted) hover:text-(--color-success)",
                feedbackGiven === "positive" && "text-(--color-success)"
              )}
              aria-label="Réponse utile"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onFeedback("negative")}
              className={cn(
                "rounded p-1 text-(--color-text-muted) hover:bg-(--color-surface-muted) hover:text-(--color-danger)",
                feedbackGiven === "negative" && "text-(--color-danger)"
              )}
              aria-label="Signaler une réponse incorrecte"
            >
              <ThumbsDown className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
