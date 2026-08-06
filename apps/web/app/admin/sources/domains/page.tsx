"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { SourceCategory, SourcePriorityLevel, TrustedDomain } from "@/lib/types";

const CATEGORY_LABELS: Record<SourceCategory, string> = {
  institutional: "Institutionnel (HAS, OMS, NICE…)",
  evidence_synthesis: "Synthèse de preuves (Cochrane…)",
  physiotherapy_specialized: "Spécialisé physiothérapie (PEDro…)",
  individual_study: "Étude individuelle",
  consensus_expert: "Consensus / avis d'experts",
  other: "Autre",
};

const TRUST_LEVEL_LABELS: Record<SourcePriorityLevel, string> = {
  a_institutional: "Niveau A — Institutionnel",
  b_evidence_synthesis: "Niveau B — Synthèse de preuves",
  c_physiotherapy_specialized: "Niveau C — Spécialisé physiothérapie",
  d_individual_study: "Niveau D — Étude individuelle",
  e_consensus_expert: "Niveau E — Consensus / expert",
  unknown: "Non précisé",
};

export default function TrustedDomainsPage() {
  const [domains, setDomains] = useState<TrustedDomain[]>([]);
  const [form, setForm] = useState({
    domain: "",
    organization_name: "",
    source_category: "institutional" as SourceCategory,
    trust_level: "a_institutional" as SourcePriorityLevel,
    country: "",
  });
  const [loading, setLoading] = useState(false);

  function load() {
    void api.get<TrustedDomain[]>("/admin/trusted-domains").then(setDomains);
  }

  useEffect(load, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post("/admin/trusted-domains", {
        domain: form.domain,
        organization_name: form.organization_name,
        source_category: form.source_category,
        trust_level: form.trust_level,
        country: form.country || null,
      });
      setForm((f) => ({ ...f, domain: "", organization_name: "", country: "" }));
      load();
    } finally {
      setLoading(false);
    }
  }

  async function handleDeactivate(id: string) {
    await api.post(`/admin/trusted-domains/${id}/deactivate`);
    load();
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Domaines de confiance</h1>
        <p className="text-sm text-(--color-text-muted)">
          Liste blanche utilisée pour limiter toute acquisition documentaire automatique aux
          domaines explicitement autorisés (section 9). Un domaine autorisé ne rend pas pour
          autant chaque document fiable : chaque import reste évalué individuellement.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-3">
          <Input
            placeholder="Domaine (ex. has-sante.fr)"
            required
            value={form.domain}
            onChange={(e) => setForm((f) => ({ ...f, domain: e.target.value }))}
          />
          <Input
            placeholder="Nom de l'organisme"
            required
            value={form.organization_name}
            onChange={(e) => setForm((f) => ({ ...f, organization_name: e.target.value }))}
          />
          <select
            value={form.source_category}
            onChange={(e) => setForm((f) => ({ ...f, source_category: e.target.value as SourceCategory }))}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <select
            value={form.trust_level}
            onChange={(e) => setForm((f) => ({ ...f, trust_level: e.target.value as SourcePriorityLevel }))}
            className="h-10 rounded-lg border border-(--color-border) bg-(--color-surface) px-3 text-sm"
          >
            {Object.entries(TRUST_LEVEL_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <Input
            placeholder="Pays / juridiction"
            value={form.country}
            onChange={(e) => setForm((f) => ({ ...f, country: e.target.value }))}
            className="col-span-2"
          />
          <Button type="submit" disabled={loading} className="col-span-2 justify-self-start">
            Ajouter le domaine
          </Button>
        </form>
      </Card>

      <Card className="divide-y divide-(--color-border)">
        {domains.map((d) => (
          <div key={d.id} className="flex items-center justify-between gap-3 p-3 text-sm">
            <div className="min-w-0">
              <p className="font-medium">
                {d.domain} {!d.is_active && <Badge tone="neutral">Désactivé</Badge>}
              </p>
              <p className="text-xs text-(--color-text-muted)">
                {d.organization_name} — {TRUST_LEVEL_LABELS[d.trust_level]}
              </p>
            </div>
            {d.is_active && (
              <Button size="sm" variant="danger" onClick={() => void handleDeactivate(d.id)}>
                Désactiver
              </Button>
            )}
          </div>
        ))}
        {domains.length === 0 && (
          <p className="p-3 text-sm text-(--color-text-muted)">Aucun domaine enregistré.</p>
        )}
      </Card>
    </div>
  );
}
