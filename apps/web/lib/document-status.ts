import type { DocumentStatus } from "@/lib/types";

type Tone = "success" | "warning" | "neutral" | "danger" | "info";

export const STATUS_TONE: Record<DocumentStatus, Tone> = {
  discovered: "info",
  metadata_pending: "info",
  downloaded: "info",
  parsed: "info",
  quality_check: "warning",
  clinical_review: "warning",
  draft: "warning",
  validated: "success",
  indexed: "success",
  rejected: "danger",
  duplicate: "danger",
  retracted: "danger",
  unverifiable: "danger",
  licence_blocked: "danger",
  parsing_failed: "danger",
  outdated: "neutral",
  archived: "neutral",
};

export const STATUS_LABEL: Record<DocumentStatus, string> = {
  discovered: "Découvert",
  metadata_pending: "Métadonnées en attente",
  downloaded: "Téléchargé",
  parsed: "Analysé",
  quality_check: "Contrôle qualité",
  clinical_review: "Revue clinique en attente",
  draft: "Brouillon",
  validated: "Validé",
  indexed: "Indexé",
  rejected: "Rejeté",
  duplicate: "Doublon",
  retracted: "Rétracté",
  unverifiable: "Invérifiable",
  licence_blocked: "Bloqué (licence)",
  parsing_failed: "Échec d'extraction",
  outdated: "Obsolète",
  archived: "Archivé",
};
