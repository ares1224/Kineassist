import Link from "next/link";

const rows = [
  {
    category: "Compte professionnel (e-mail, nom affiché, rôle)",
    duration: "Durée de vie du compte",
    deletion: "Suppression manuelle par le kinésithérapeute ou un administrateur",
  },
  {
    category: "Conversations et messages anonymisés",
    duration: "Configurable (par défaut 180 jours), purge automatique",
    deletion: "Suppression individuelle à tout moment, ou avec le compte",
  },
  {
    category: "Documents de la base de connaissances",
    duration: "Conservés avec historique de version tant que pertinents",
    deletion: "Archivage (jamais de suppression silencieuse de l'historique)",
  },
  {
    category: "Journaux techniques (sans contenu clinique)",
    duration: "Rotation courte, à des fins de fiabilité uniquement",
    deletion: "Purge automatique périodique",
  },
  {
    category: "Événements de sécurité / récupération (métriques uniquement)",
    duration: "Selon la politique de rétention interne",
    deletion: "Aucune donnée clinique en texte libre n'y est stockée",
  },
];

export default function DataRetentionPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 text-sm leading-relaxed text-(--color-text)">
      <Link href="/" className="text-xs font-medium text-(--color-accent) hover:underline">
        ← Retour à KinéAssist
      </Link>
      <h1 className="mt-4 text-xl font-semibold">Données conservées</h1>
      <p className="mt-2 text-(--color-text-muted)">
        Détail des catégories de données fonctionnelles conservées par KinéAssist, leur durée
        indicative et les modalités de suppression. Voir aussi la{" "}
        <Link href="/privacy" className="text-(--color-accent) hover:underline">
          politique de confidentialité
        </Link>
        .
      </p>

      <div className="mt-6 overflow-x-auto rounded-lg border border-(--color-border)">
        <table className="w-full min-w-[560px] text-left text-xs">
          <thead className="bg-(--color-surface-muted) text-(--color-text-muted)">
            <tr>
              <th className="px-3 py-2 font-medium">Catégorie</th>
              <th className="px-3 py-2 font-medium">Durée</th>
              <th className="px-3 py-2 font-medium">Suppression</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.category} className="border-t border-(--color-border)">
                <td className="px-3 py-2">{row.category}</td>
                <td className="px-3 py-2 text-(--color-text-muted)">{row.duration}</td>
                <td className="px-3 py-2 text-(--color-text-muted)">{row.deletion}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
