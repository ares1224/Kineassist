"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { KnowledgeSource } from "@/lib/types";

export default function SourcesPage() {
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [form, setForm] = useState({ name: "", organization_type: "", country_or_jurisdiction: "", website: "" });
  const [loading, setLoading] = useState(false);

  function load() {
    void api.get<KnowledgeSource[]>("/admin/sources").then(setSources);
  }

  useEffect(load, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post("/admin/sources", {
        name: form.name,
        organization_type: form.organization_type || null,
        country_or_jurisdiction: form.country_or_jurisdiction || null,
        website: form.website || null,
      });
      setForm({ name: "", organization_type: "", country_or_jurisdiction: "", website: "" });
      load();
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Organismes / sources documentaires</h1>
        <p className="text-sm text-(--color-text-muted)">
          Ex. Haute Autorité de santé, OMS, NICE, Cochrane, société savante — requis avant
          d&apos;importer un document.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-3">
          <Input
            placeholder="Nom (ex. Haute Autorité de santé)"
            required
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            className="col-span-2"
          />
          <Input
            placeholder="Type d'organisme (ex. agence publique)"
            value={form.organization_type}
            onChange={(e) => setForm((f) => ({ ...f, organization_type: e.target.value }))}
          />
          <Input
            placeholder="Pays / juridiction"
            value={form.country_or_jurisdiction}
            onChange={(e) => setForm((f) => ({ ...f, country_or_jurisdiction: e.target.value }))}
          />
          <Input
            placeholder="Site web officiel"
            value={form.website}
            onChange={(e) => setForm((f) => ({ ...f, website: e.target.value }))}
            className="col-span-2"
          />
          <Button type="submit" disabled={loading} className="col-span-2 justify-self-start">
            Ajouter la source
          </Button>
        </form>
      </Card>

      <Card className="divide-y divide-(--color-border)">
        {sources.map((s) => (
          <div key={s.id} className="p-3 text-sm">
            <p className="font-medium">{s.name}</p>
            <p className="text-xs text-(--color-text-muted)">
              {[s.organization_type, s.country_or_jurisdiction].filter(Boolean).join(" · ")}
            </p>
          </div>
        ))}
        {sources.length === 0 && (
          <p className="p-3 text-sm text-(--color-text-muted)">Aucune source enregistrée.</p>
        )}
      </Card>
    </div>
  );
}
