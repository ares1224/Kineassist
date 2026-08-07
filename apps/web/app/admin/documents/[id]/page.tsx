"use client";

import { use, useEffect, useState, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { STATUS_LABEL, STATUS_TONE } from "@/lib/document-status";
import type { KnowledgeChunk, KnowledgeDocument } from "@/lib/types";

export default function DocumentDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [document, setDocument] = useState<KnowledgeDocument | null>(null);
  const [chunks, setChunks] = useState<KnowledgeChunk[]>([]);
  const [busy, setBusy] = useState(false);

  function load() {
    void api.get<KnowledgeDocument>(`/admin/documents/${id}`).then(setDocument);
    void api.get<KnowledgeChunk[]>(`/admin/documents/${id}/chunks`).then(setChunks);
  }

  useEffect(load, [id]);

  async function handleValidate() {
    setBusy(true);
    try {
      const updated = await api.post<KnowledgeDocument>(`/admin/documents/${id}/validate`);
      setDocument(updated);
    } finally {
      setBusy(false);
    }
  }

  async function handleArchive() {
    setBusy(true);
    try {
      const updated = await api.post<KnowledgeDocument>(`/admin/documents/${id}/archive`);
      setDocument(updated);
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!window.confirm("Rejeter ce document ? Il ne sera plus jamais utilisé en génération.")) {
      return;
    }
    setBusy(true);
    try {
      const updated = await api.post<KnowledgeDocument>(`/admin/documents/${id}/reject`);
      setDocument(updated);
    } finally {
      setBusy(false);
    }
  }

  if (!document) return <p className="text-sm text-(--color-text-muted)">Chargement…</p>;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold">{document.title}</h1>
          <p className="text-sm text-(--color-text-muted)">
            {document.specialty} · {document.chunk_count} passage(s) indexé(s)
          </p>
        </div>
        <Badge tone={STATUS_TONE[document.status]}>
          {STATUS_LABEL[document.status]}
        </Badge>
      </div>

      {document.extraction_warning && (
        <div className="flex items-start gap-2 rounded-lg border border-(--color-warning) bg-(--color-warning-bg) p-3 text-sm text-(--color-warning)">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <p>{document.extraction_warning}</p>
        </div>
      )}

      <Card className="grid grid-cols-2 gap-x-6 gap-y-2 p-4 text-sm">
        <Field label="Auteur / organisme" value={document.author} />
        <Field label="Territoire" value={document.territory} />
        <Field label="Niveau de preuve" value={document.evidence_level} />
        <Field label="Langue" value={document.language} />
        <Field label="Dernière revue" value={document.last_reviewed_date} />
        <Field label="Version" value={document.version_label} />
        <Field
          label="URL officielle"
          value={
            document.official_url ? (
              <a
                href={document.official_url}
                target="_blank"
                rel="noreferrer"
                className="text-(--color-accent) hover:underline"
              >
                {document.official_url}
              </a>
            ) : null
          }
        />
        <Field label="Checksum" value={document.checksum.slice(0, 16) + "…"} mono />
      </Card>

      <div className="flex gap-2">
        {document.status !== "validated" && (
          <Button onClick={handleValidate} disabled={busy}>
            Valider ce document
          </Button>
        )}
        {document.status !== "archived" && (
          <Button onClick={handleArchive} disabled={busy} variant="secondary">
            Archiver
          </Button>
        )}
        {document.status !== "rejected" && document.status !== "validated" && (
          <Button onClick={handleReject} disabled={busy} variant="danger">
            Supprimer
          </Button>
        )}
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold">Passages indexés ({chunks.length})</h2>
        <div className="space-y-2">
          {chunks.map((chunk) => (
            <Card key={chunk.id} className="p-3 text-xs">
              <p className="mb-1 text-(--color-text-muted)">
                {chunk.section_title ?? "Sans titre de section"}
                {chunk.page_number ? ` · page ${chunk.page_number}` : ""} · {chunk.token_count} tokens
                (est.)
              </p>
              <p className="whitespace-pre-wrap text-(--color-text)">{chunk.content}</p>
            </Card>
          ))}
          {chunks.length === 0 && (
            <p className="text-sm text-(--color-text-muted)">Aucun passage extrait.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function Field({ label, value, mono }: { label: string; value: ReactNode; mono?: boolean }) {
  return (
    <div>
      <p className="text-xs text-(--color-text-muted)">{label}</p>
      <p className={mono ? "font-mono text-xs" : ""}>{value || "—"}</p>
    </div>
  );
}
