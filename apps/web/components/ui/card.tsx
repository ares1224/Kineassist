import type { HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-(--color-border) bg-(--color-surface) shadow-sm",
        className
      )}
      {...props}
    />
  );
}

export function Badge({
  className,
  tone = "neutral",
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: "neutral" | "success" | "warning" | "danger" | "info" }) {
  const toneClasses: Record<string, string> = {
    neutral: "bg-(--color-surface-muted) text-(--color-text-muted)",
    success: "bg-(--color-success-bg) text-(--color-success)",
    warning: "bg-(--color-warning-bg) text-(--color-warning)",
    danger: "bg-(--color-danger-bg) text-(--color-danger)",
    info: "bg-(--color-surface-muted) text-(--color-accent)",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        toneClasses[tone],
        className
      )}
      {...props}
    />
  );
}
