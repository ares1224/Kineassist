import { ShieldAlert } from "lucide-react";

export function PiiWarningBanner() {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-(--color-warning) bg-(--color-warning-bg) px-3 py-2 text-xs text-(--color-warning)">
      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <p>
        N&apos;inscrivez aucune information permettant d&apos;identifier un patient : nom, prénom,
        date de naissance exacte, adresse, téléphone, e-mail, numéro de sécurité sociale, numéro de
        dossier ou établissement identifiable.
      </p>
    </div>
  );
}
