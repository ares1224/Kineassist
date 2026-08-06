import { Badge } from "@/components/ui/card";
import type { DocumentationLevel } from "@/lib/types";

const LABELS: Record<DocumentationLevel, { label: string; tone: "success" | "warning" | "danger" }> = {
  solid: { label: "Documentation solide", tone: "success" },
  partial: { label: "Documentation partielle", tone: "warning" },
  insufficient: { label: "Informations insuffisantes", tone: "danger" },
  contradictory: { label: "Sources contradictoires", tone: "warning" },
};

export function DocumentationLevelBadge({ level }: { level: DocumentationLevel }) {
  const info = LABELS[level];
  return <Badge tone={info.tone}>{info.label}</Badge>;
}
