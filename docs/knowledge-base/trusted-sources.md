# Sources de confiance

Liste des institutions/organismes que la campagne d'acquisition cible en priorité, et mécanisme
de liste blanche des domaines (`TrustedSourceDomain`, `/admin/trusted-domains`).

## Bases bibliographiques

PubMed/MEDLINE, Europe PMC, PEDro, DiTA, Crossref (vérification de DOI uniquement) — voir
[source-policy.md](source-policy.md).

## Institutions sanitaires (référence, à ajouter en liste blanche selon les besoins)

Haute Autorité de santé, Organisation mondiale de la Santé, NICE, Santé publique France,
ministère chargé de la Santé, ANSM, Institut national du cancer, autorités sanitaires
européennes, Centers for Disease Control and Prevention (quand pertinent).

## Organismes professionnels et sociétés savantes (référence)

Academy of Neurologic Physical Therapy, American Physical Therapy Association, *Journal of
Neurologic Physical Therapy*, *Journal of Orthopaedic and Sports Physical Therapy*, Bárány
Society, American Academy of Otolaryngology–Head and Neck Surgery, American Academy of
Neurology, European Academy of Neurology, European Society for Neurorehabilitation, World
Physiotherapy, Chartered Society of Physiotherapy, Australian Physiotherapy Association,
sociétés savantes de médecine physique et de réadaptation, d'ORL/otoneurologie/neurologie,
organismes professionnels français reconnus.

## Ajouter un domaine en liste blanche

```bash
curl -X POST http://localhost:8000/admin/trusted-domains \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "has-sante.fr",
    "organization_name": "Haute Autorité de santé",
    "source_category": "institutional",
    "trust_level": "a_institutional",
    "country": "France"
  }'
```

(Ou via l'interface admin `/admin/sources/domains`.)

**Important** : une entrée en liste blanche autorise l'*acquisition* depuis ce domaine ; elle ne
rend **jamais** un document individuel automatiquement fiable — chaque document reste validé un
par un (`requires_manual_review` par défaut à `true`).
