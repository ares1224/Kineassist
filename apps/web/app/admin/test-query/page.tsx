"use client";

import { useState, type FormEvent } from "react";

import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";

interface TestQueryResultItem {
  chunk_id: string;
  document_title: string;
  section_title: string | null;
  page_number: number | null;
  excerpt: string;
  lexical_score: number;
  vector_score: number;
  rerank_score: number;
}

export default function TestQueryPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TestQueryResultItem[] | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await api.post<{ results: TestQueryResultItem[] }>("/admin/documents/test-query", {
        query,
        top_k: 8,
      });
      setResults(res.results);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Tester la récupération</h1>
        <p className="text-sm text-(--color-text-muted)">
          Interroge l&apos;index validé (recherche hybride + reranking) sans passer par le LLM, pour
          vérifier qu&apos;une source produit les bons passages avant de lui faire confiance.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ex. douleur antérieure d'épaule en élévation"
          required
        />
        <Button type="submit" disabled={loading}>
          {loading ? "Recherche…" : "Rechercher"}
        </Button>
      </form>

      {results && (
        <div className="space-y-2">
          {results.map((r) => (
            <Card key={r.chunk_id} className="p-3 text-sm">
              <div className="mb-1 flex items-center justify-between text-xs text-(--color-text-muted)">
                <span>
                  {r.document_title}
                  {r.section_title ? ` — ${r.section_title}` : ""}
                  {r.page_number ? `, page ${r.page_number}` : ""}
                </span>
                <span className="font-mono">
                  lex {r.lexical_score.toFixed(2)} · vec {r.vector_score.toFixed(2)} · rerank{" "}
                  {r.rerank_score.toFixed(2)}
                </span>
              </div>
              <p className="text-(--color-text)">{r.excerpt}</p>
            </Card>
          ))}
          {results.length === 0 && (
            <p className="text-sm text-(--color-text-muted)">
              Aucun passage pertinent trouvé dans les documents validés.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
