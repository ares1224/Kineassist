"use client";

import { AlertTriangle, Eye, Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { PiiWarningBanner } from "@/components/pii-warning-banner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { PiiPreviewResult } from "@/lib/types";

const MAX_LENGTH = 4000;

export function ChatInput({
  onSend,
  disabled,
}: {
  onSend: (content: string) => void;
  disabled?: boolean;
}) {
  const [value, setValue] = useState("");
  const [preview, setPreview] = useState<PiiPreviewResult | null>(null);
  const [showPreviewDetail, setShowPreviewDetail] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!value.trim()) {
      setPreview(null);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      try {
        const result = await api.post<PiiPreviewResult>("/conversations/pii-preview", {
          content: value,
        });
        setPreview(result);
      } catch {
        setPreview(null);
      }
    }, 400);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [value]);

  function handleSend() {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    if (preview?.blocked) return;
    onSend(trimmed);
    setValue("");
    setPreview(null);
    setShowPreviewDetail(false);
    textareaRef.current?.focus();
  }

  return (
    <div className="border-t border-(--color-border) bg-(--color-surface) p-3">
      <div className="mx-auto flex max-w-3xl flex-col gap-2">
        <PiiWarningBanner />

        {preview?.blocked && (
          <div className="flex items-start gap-2 rounded-lg border border-(--color-danger) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger)">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <p>
              Ce message semble contenir une donnée identifiante ({preview.matches.map((m) => m.category).join(", ")}).
              Il ne sera pas envoyé : merci de reformuler sans nom, date de naissance, coordonnées ou identifiant.
            </p>
          </div>
        )}

        {!preview?.blocked && preview && preview.matches.length > 0 && (
          <div className="rounded-lg border border-(--color-warning) bg-(--color-warning-bg) px-3 py-2 text-xs text-(--color-warning)">
            <div className="flex items-center justify-between gap-2">
              <span>
                {preview.matches.length} élément(s) seront automatiquement supprimés avant l&apos;envoi.
              </span>
              <button
                type="button"
                onClick={() => setShowPreviewDetail((v) => !v)}
                className="inline-flex items-center gap-1 font-medium underline-offset-2 hover:underline"
              >
                <Eye className="h-3 w-3" /> {showPreviewDetail ? "Masquer" : "Aperçu"}
              </button>
            </div>
            {showPreviewDetail && preview.cleaned_preview && (
              <p className="mt-1.5 rounded bg-(--color-surface) p-2 text-(--color-text)">
                {preview.cleaned_preview}
              </p>
            )}
          </div>
        )}

        <div className="flex items-end gap-2">
          <Textarea
            ref={textareaRef}
            value={value}
            maxLength={MAX_LENGTH}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Décrivez la situation clinique (symptômes, contexte, évolution, examen)…"
            rows={2}
            disabled={disabled}
            aria-label="Message"
          />
          <Button
            onClick={handleSend}
            disabled={disabled || !value.trim() || preview?.blocked}
            size="md"
            aria-label="Envoyer"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
        <p className="text-right text-[11px] text-(--color-text-muted)">
          {value.length}/{MAX_LENGTH}
        </p>
      </div>
    </div>
  );
}
