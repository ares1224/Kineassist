"use client";

import { ExternalLink, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Citation } from "@/lib/types";

export function CitationPanel({
  citation,
  onClose,
}: {
  citation: Citation | null;
  onClose: () => void;
}) {
  if (!citation) {
    return (
      <aside className="hidden w-80 shrink-0 border-l border-(--color-border) bg-(--color-surface) p-4 lg:block">
        <p className="text-sm text-(--color-text-muted)">
          Cliquez sur une citation numérotée dans une réponse pour afficher la source
          correspondante ici.
        </p>
      </aside>
    );
  }

  return (
    <aside className="w-80 shrink-0 border-l border-(--color-border) bg-(--color-surface) p-4">
      <div className="mb-3 flex items-start justify-between gap-2">
        <h2 className="text-sm font-semibold text-(--color-text)">Source citée [{citation.ref}]</h2>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Fermer le panneau">
          <X className="h-4 w-4" />
        </Button>
      </div>

      <div className="space-y-3 text-sm">
        <div>
          <p className="font-medium text-(--color-text)">{citation.document_title}</p>
          {citation.organization && (
            <p className="text-(--color-text-muted)">
              {citation.organization}
              {citation.year ? ` · ${citation.year}` : ""}
            </p>
          )}
        </div>

        {(citation.section || citation.page) && (
          <p className="text-xs text-(--color-text-muted)">
            {citation.section && <>Section : {citation.section}</>}
            {citation.section && citation.page ? " — " : ""}
            {citation.page && <>page {citation.page}</>}
          </p>
        )}

        <div className="rounded-lg border border-(--color-border) bg-(--color-surface-muted) p-3 text-xs leading-relaxed text-(--color-text)">
          « {citation.excerpt} »
        </div>

        {citation.official_url && (
          <a
            href={citation.official_url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 text-xs font-medium text-(--color-accent) hover:underline"
          >
            Voir la source officielle <ExternalLink className="h-3 w-3" />
          </a>
        )}
      </div>
    </aside>
  );
}
