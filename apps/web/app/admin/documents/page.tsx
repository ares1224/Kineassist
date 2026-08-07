"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { STATUS_LABEL, STATUS_TONE } from "@/lib/document-status";
import { EVIDENCE_LEVELS, SPECIALTIES } from "@/lib/specialties";
import type { KnowledgeDocument, KnowledgeSource } from "@/lib/types";

const PENDING_STATUSES = new Set<KnowledgeDocument["status"]>([
  "discovered",
  "metadata_pending",
  "downloaded",
  "parsed",
  "quality_check",
  "clinical_review",
  "draft",
]);

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [form, setForm] = useState({
    source_id: "",
    title: "",
    specialty: SPECIALTIES[0]?.value ?? "",
    author: "",
    evidence_level: "unknown",
    official_url: "",
    territory: "",
  });
  const [file, setFile] = useState<File | null>(null);

  function loadDocuments() {
    void api.get<KnowledgeDocument[]>("/admin/documents").then(setDocuments);
  }

  useEffect(() => {
    loadDocuments();
    void api.get<KnowledgeSource[]>("/admin/sources").then(setSources);
  }, []);

  async function handleValidate(id: string) {
    setBusyId(id);
    try {
      const updated = await api.post<KnowledgeDocument>(`/admin/documents/${id}/validate`);
      setDocuments((docs) => docs.map((d) => (d.id === id ? updated : d)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Échec de la validation.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleReject(id: string) {
    if (!window.confirm("Rejeter ce document ? Il ne sera plus jamais utilisé en génération.")) {
      return;
    }
    setBusyId(id);
    try {
      const updated = await api.post<KnowledgeDocument>(`/admin/documents/${id}/reject`);
      setDocuments((docs) => docs.map((d) => (d.id === id ? updated : d)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Échec du rejet.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const data = new FormData();
      data.set("source_id", form.source_id);
      data.set("title", form.title);
      data.set("specialty", form.specialty);
      if (form.author) data.set("author", form.author);
      data.set("evidence_level", form.evidence_level);
      if (form.official_url) data.set("official_url", form.official_url);
      if (form.territory) data.set("territory", form.territory);
      data.set("file", file);

      await api.postForm("/admin/documents", data);
      setForm((f) => ({ ...f, title: "", author: "", official_url: "" }));
      setFile(null);
      loadDocuments();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Échec de l'import.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Base de connaissances</h1>
        <p className="text-sm text-(--color-text-muted)">
          Importez un document (PDF, texte, Markdown, HTML). Il reste en statut « brouillon » —
          non utilisé en génération — jusqu&apos;à validation explicite.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleUpload} className="grid grid-cols-2 gap-3">
          <select
            required
            value={form.source_id}
            onChange={(e) => setForm((f) => ({ ...f, source_id: e.target.value }))}
            className="col-span-2 h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            <option value="">— Sélectionner une source —</option>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>

          <Input
            placeholder="Titre du document"
            required
            className="col-span-2"
            value={form.title}
            onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
          />

          <select
            value={form.specialty}
            onChange={(e) => setForm((f) => ({ ...f, specialty: e.target.value }))}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            {SPECIALTIES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>

          <select
            value={form.evidence_level}
            onChange={(e) => setForm((f) => ({ ...f, evidence_level: e.target.value }))}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            {EVIDENCE_LEVELS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>

          <Input
            placeholder="Auteur (optionnel)"
            value={form.author}
            onChange={(e) => setForm((f) => ({ ...f, author: e.target.value }))}
          />
          <Input
            placeholder="Territoire (ex. France)"
            value={form.territory}
            onChange={(e) => setForm((f) => ({ ...f, territory: e.target.value }))}
          />
          <Input
            placeholder="URL officielle (optionnel)"
            className="col-span-2"
            value={form.official_url}
            onChange={(e) => setForm((f) => ({ ...f, official_url: e.target.value }))}
          />

          <input
            type="file"
            required
            accept=".pdf,.txt,.md,.markdown,.html,.htm"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="col-span-2 text-sm"
          />

          {error && <p className="col-span-2 text-sm text-(--color-danger)">{error}</p>}

          <Button type="submit" disabled={uploading} className="col-span-2 justify-self-start">
            {uploading ? "Import en cours…" : "Importer le document"}
          </Button>
        </form>
      </Card>

      <Card className="divide-y divide-(--color-border)">
        {documents.map((doc) => (
          <div key={doc.id} className="flex items-center justify-between gap-3 p-3 text-sm">
            <Link
              href={`/admin/documents/${doc.id}`}
              className="min-w-0 flex-1 hover:opacity-80"
            >
              <p className="truncate font-medium">{doc.title}</p>
              <p className="truncate text-xs text-(--color-text-muted)">
                {doc.specialty} · {doc.chunk_count} passage(s)
                {doc.extraction_warning ? " · ⚠ extraction incomplète" : ""}
              </p>
            </Link>
            <Badge tone={STATUS_TONE[doc.status]}>{STATUS_LABEL[doc.status]}</Badge>
            {PENDING_STATUSES.has(doc.status) && (
              <div className="flex shrink-0 gap-2">
                <Button size="sm" onClick={() => handleValidate(doc.id)} disabled={busyId === doc.id}>
                  Valider
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => handleReject(doc.id)}
                  disabled={busyId === doc.id}
                >
                  Supprimer
                </Button>
              </div>
            )}
          </div>
        ))}
        {documents.length === 0 && (
          <p className="p-3 text-sm text-(--color-text-muted)">Aucun document importé.</p>
        )}
      </Card>
    </div>
  );
}
