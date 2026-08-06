import Link from "next/link";

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-10 text-sm leading-relaxed text-(--color-text)">
      <Link href="/" className="text-xs font-medium text-(--color-accent) hover:underline">
        ← Retour à KinéAssist
      </Link>
      <h1 className="mt-4 text-xl font-semibold">Politique de confidentialité</h1>

      <section className="mt-6 space-y-2">
        <h2 className="font-semibold">Finalité</h2>
        <p>
          KinéAssist est un assistant de raisonnement clinique réservé aux masseurs-kinésithérapeutes.
          Il aide à formuler des hypothèses différentielles, repérer des drapeaux rouges et consulter
          des recommandations documentées. Il ne réalise jamais de diagnostic autonome et ne remplace
          ni l&apos;examen clinique, ni l&apos;avis d&apos;un médecin, ni les services d&apos;urgence.
        </p>
      </section>

      <section className="mt-6 space-y-2">
        <h2 className="font-semibold">Anonymisation systématique</h2>
        <p>
          Avant tout envoi au modèle et avant tout enregistrement, chaque message est analysé par un
          détecteur de données identifiantes (noms, dates de naissance exactes, adresses, téléphones,
          e-mails, numéros de sécurité sociale, identifiants de dossier, etc.). Les éléments détectés
          sont remplacés par des balises génériques. En cas de risque élevé, le message n&apos;est ni
          transmis ni enregistré : il vous est demandé de reformuler.
        </p>
      </section>

      <section className="mt-6 space-y-2">
        <h2 className="font-semibold">Ce qui n&apos;est jamais conservé</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Le texte brut d&apos;un message avant anonymisation.</li>
          <li>Toute donnée permettant d&apos;identifier une personne suivie par vos soins.</li>
          <li>Un identifiant patient — seul un identifiant de conversation anonyme existe.</li>
          <li>Aucune conversation n&apos;est utilisée pour l&apos;entraînement d&apos;un modèle.</li>
        </ul>
      </section>

      <section className="mt-6 space-y-2">
        <h2 className="font-semibold">Vos droits</h2>
        <p>
          Vous pouvez supprimer individuellement une conversation à tout moment, ou demander la
          suppression complète de votre compte et de l&apos;ensemble de vos conversations. Voir la
          page{" "}
          <Link href="/data-retention" className="text-(--color-accent) hover:underline">
            Données conservées
          </Link>{" "}
          pour le détail des durées de conservation.
        </p>
      </section>

      <section className="mt-6 space-y-2">
        <h2 className="font-semibold">Sécurité</h2>
        <p>
          Les données sont chiffrées en transit (TLS) et au repos. Les journaux techniques ne
          contiennent jamais de contenu clinique. L&apos;accès aux conversations est strictement
          limité au professionnel propriétaire de son compte.
        </p>
      </section>

      <p className="mt-8 text-xs text-(--color-text-muted)">
        Ce document est fourni à titre indicatif dans le cadre d&apos;un MVP. Voir le dossier{" "}
        <code>compliance/</code> du dépôt pour les points restant à faire vérifier par un juriste et
        un spécialiste des dispositifs médicaux avant toute mise en production.
      </p>
    </div>
  );
}
