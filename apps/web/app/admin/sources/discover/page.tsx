"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink } from "lucide-react";

import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { SPECIALTIES } from "@/lib/specialties";
import type { KnowledgeSource, PubMedCandidate } from "@/lib/types";

export default function DiscoverPubMedPage() {
  const [query, setQuery] = useState("");
  const [candidates, setCandidates] = useState<PubMedCandidate[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [sourceId, setSourceId] = useState("");
  const [specialty, setSpecialty] = useState(SPECIALTIES[0]?.value ?? "");
  const [importing, setImporting] = useState<string | null>(null);
  const [imported, setImported] = useState<Record<string, boolean>>({});

  useEffect(() => {
    void api.get<KnowledgeSource[]>("/admin/sources").then(setSources);
  }, []);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    setCandidates(null);
    try {
      const res = await api.post<{ candidates: PubMedCandidate[] }>("/admin/sources/discover/pubmed", {
        query,
        retmax: 15,
      });
      setCandidates(res.candidates);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Échec de la recherche PubMed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleImport(pmid: string) {
    if (!sourceId) {
      setError("Sélectionnez d'abord une source (organisme) et une spécialité ci-dessus.");
      return;
    }
    setImporting(pmid);
    setError(null);
    try {
      await api.post("/admin/sources/import/pubmed", { pmid, source_id: sourceId, specialty });
      setImported((prev) => ({ ...prev, [pmid]: true }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Échec de l'import.");
    } finally {
      setImporting(null);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Découverte PubMed</h1>
        <p className="text-sm text-(--color-text-muted)">
          Recherche manuelle dans PubMed (NCBI E-utilities). Aucun résultat n&apos;est indexé
          automatiquement : chaque import crée un document au statut « revue clinique en attente »,
          à valider explicitement avant qu&apos;il ne soit utilisable en génération.
        </p>
      </div>

      <Card className="p-4 space-y-3">
        <form onSubmit={handleSearch} className="flex gap-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ex. rotator cuff tendinopathy exercise randomized"
            required
          />
          <Button type="submit" disabled={loading}>
            {loading ? "Recherche…" : "Rechercher"}
          </Button>
        </form>

        <div className="grid grid-cols-2 gap-3 border-t border-(--color-border) pt-3">
          <select
            value={sourceId}
            onChange={(e) => setSourceId(e.target.value)}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            <option value="">— Source pour l&apos;import —</option>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <select
            value={specialty}
            onChange={(e) => setSpecialty(e.target.value)}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            {SPECIALTIES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
      </Card>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-(--color-danger) bg-(--color-danger-bg) p-3 text-sm text-(--color-danger)">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {candidates && (
        <div className="space-y-2">
          <p className="text-xs text-(--color-text-muted)">
            {candidates.length} résultat(s) — vérifiez individuellement chaque candidat avant import
            (voir section 3 : PubMed sert à retrouver la publication, pas à la citer directement).
          </p>
          {candidates.map((c) => (
            <Card key={c.pmid} className="p-4 text-sm">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium">{c.title}</p>
                  <p className="mt-0.5 text-xs text-(--color-text-muted)">
                    {c.authors.slice(0, 3).join(", ")}
                    {c.authors.length > 3 ? " et al." : ""} — {c.journal} ({c.publication_year})
                  </p>
                  <p className="mt-0.5 text-xs text-(--color-text-muted)">
                    PMID {c.pmid}
                    {c.doi ? ` · DOI ${c.doi}` : ""}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {c.is_retracted && <Badge tone="danger">Rétracté</Badge>}
                    {c.has_correction && <Badge tone="warning">Correction publiée</Badge>}
                    {c.is_review_or_meta_analysis && <Badge tone="info">Revue / méta-analyse</Badge>}
                    {c.is_randomized_controlled_trial && <Badge tone="info">Essai randomisé</Badge>}
                    {!c.full_text_available && <Badge tone="neutral">Résumé seul (PMC indisponible)</Badge>}
                  </div>
                  {c.abstract && (
                    <p className="mt-2 line-clamp-3 text-xs text-(--color-text)">{c.abstract}</p>
                  )}
                  <a
                    href={c.pubmed_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-flex items-center gap-1 text-xs text-(--color-accent) hover:underline"
                  >
                    Voir sur PubMed <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
                <div className="shrink-0">
                  {c.already_imported || imported[c.pmid] ? (
                    <Badge tone="success">
                      <CheckCircle2 className="mr-1 h-3 w-3" /> Importé
                    </Badge>
                  ) : c.is_retracted ? (
                    <Button size="sm" variant="secondary" disabled>
                      Rétracté — non importable
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      disabled={importing === c.pmid}
                      onClick={() => void handleImport(c.pmid)}
                    >
                      {importing === c.pmid ? "Import…" : "Importer"}
                    </Button>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
