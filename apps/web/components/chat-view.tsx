"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle } from "lucide-react";

import { ChatInput } from "@/components/chat-input";
import { CitationPanel } from "@/components/citation-panel";
import { MessageBubble } from "@/components/message-bubble";
import { Sidebar } from "@/components/sidebar";
import { api, getMessage, retryMessageStream, sendMessageStream, type StreamHandlers } from "@/lib/api";
import type { Citation, Conversation, ConversationDetail, Message } from "@/lib/types";

// Si aucun événement SSE n'arrive pendant ce délai, on suppose le flux
// bloqué (proxy, coupure réseau) et on bascule sur une vérification directe
// du statut du message côté serveur plutôt que de laisser l'utilisateur
// face à un indicateur figé indéfiniment (section 30).
//
// 25s (pas 12s) : depuis le 2026-08-09, le brouillon n'est plus révélé
// token par token pendant la génération (il l'est une seule fois, déjà
// vérifié — voir `apps/api/app/routers/conversations.py`), donc plus aucun
// événement "token" n'arrive pour réinitialiser le watchdog entre le statut
// "generating" et la réponse finale. Les latences Groq réellement observées
// (génération + vérification) vont de quelques secondes à ~50s selon la
// longueur de la réponse ; 12s aurait déclenché le mode "secours" (bascule
// sur sondage direct du serveur) sur la plupart des réponses normales.
const WATCHDOG_TIMEOUT_MS = 25_000;
const FALLBACK_POLL_INTERVAL_MS = 2_500;
const FALLBACK_POLL_MAX_ATTEMPTS = 24; // ~60s

const STATUS_LABELS: Record<string, string> = {
  retrieving: "Recherche documentaire…",
  generating: "Analyse…",
  verifying: "Vérification…",
};

export function ChatView({ conversationId }: { conversationId: string | null }) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(Boolean(conversationId));
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const [statusLabel, setStatusLabel] = useState<string | null>(null);
  const [slowNotice, setSlowNotice] = useState(false);
  const [sending, setSending] = useState(false);
  const [blockedNotice, setBlockedNotice] = useState<{ message: string; categories: string[] } | null>(
    null
  );
  const [errorNotice, setErrorNotice] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [feedbackByMessage, setFeedbackByMessage] = useState<Record<string, "positive" | "negative">>({});
  const [showScrollToBottom, setShowScrollToBottom] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const scrollContainerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!conversationId) {
      setMessages([]);
      return;
    }
    setLoadingHistory(true);
    api
      .get<ConversationDetail>(`/conversations/${conversationId}`)
      .then((detail) => setMessages(detail.messages))
      .finally(() => setLoadingHistory(false));
  }, [conversationId]);

  // Auto-scroll uniquement si l'utilisateur est déjà proche du bas — s'il a
  // remonté pour relire un ancien message, on ne le force pas à revenir en
  // bas (section 20).
  useEffect(() => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
    if (distanceFromBottom < 200) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
      setShowScrollToBottom(false);
    } else {
      setShowScrollToBottom(true);
    }
  }, [messages, streamingText]);

  function scrollToBottom() {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    setShowScrollToBottom(false);
  }

  const watchdogTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollCancelledRef = useRef(false);

  function clearWatchdog() {
    if (watchdogTimerRef.current) {
      clearTimeout(watchdogTimerRef.current);
      watchdogTimerRef.current = null;
    }
    pollCancelledRef.current = true;
    setSlowNotice(false);
  }

  function finalizeCompletedMessage(
    targetId: string,
    assistantMessageId: string,
    content: string,
    documentationLevel: string | null,
    citations: Citation[] | null,
    replacingId?: string
  ) {
    setMessages((prev) => {
      const withoutReplaced = replacingId ? prev.filter((m) => m.id !== replacingId) : prev;
      return [
        ...withoutReplaced,
        {
          id: assistantMessageId,
          role: "assistant" as const,
          content,
          documentation_level: documentationLevel as Message["documentation_level"],
          citations,
          status: "completed" as const,
          created_at: new Date().toISOString(),
        },
      ];
    });
  }

  function markMessageFailed(assistantMessageId: string, partialContent: string, replacingId?: string) {
    setMessages((prev) => {
      const withoutReplaced = replacingId ? prev.filter((m) => m.id !== replacingId) : prev;
      return [
        ...withoutReplaced,
        {
          id: assistantMessageId,
          role: "assistant" as const,
          content: partialContent,
          documentation_level: null,
          citations: null,
          status: "failed" as const,
          created_at: new Date().toISOString(),
        },
      ];
    });
  }

  // Filet de secours (section 28/30) : si aucun événement SSE n'arrive
  // pendant WATCHDOG_TIMEOUT_MS, on interroge directement le serveur pour
  // l'état final du message plutôt que de laisser l'interface figée — la
  // base de données reste la source de vérité, jamais le flux lui-même.
  function armWatchdog(targetId: string, assistantMessageId: string, replacingId?: string) {
    pollCancelledRef.current = false;
    watchdogTimerRef.current = setTimeout(async () => {
      setSlowNotice(true);
      for (let attempt = 0; attempt < FALLBACK_POLL_MAX_ATTEMPTS; attempt++) {
        if (pollCancelledRef.current) return;
        await new Promise((resolve) => setTimeout(resolve, FALLBACK_POLL_INTERVAL_MS));
        if (pollCancelledRef.current) return;
        try {
          const message = await getMessage(targetId, assistantMessageId);
          if (message.status === "completed") {
            finalizeCompletedMessage(
              targetId,
              message.id,
              message.content,
              message.documentation_level,
              (message.citations as Citation[] | null) ?? null,
              replacingId
            );
            setSending(false);
            setStreamingText(null);
            setStatusLabel(null);
            setSlowNotice(false);
            return;
          }
          if (message.status === "failed") {
            markMessageFailed(message.id, message.content, replacingId);
            setSending(false);
            setStreamingText(null);
            setStatusLabel(null);
            setSlowNotice(false);
            return;
          }
        } catch {
          // le prochain essai réessaiera ; ne pas abandonner sur un aléa réseau isolé
        }
      }
      // Délai maximal dépassé sans résolution : on informe sans effacer l'historique.
      setErrorNotice(
        "La réponse prend anormalement longtemps. Actualisez la page dans quelques instants : " +
          "si elle a été générée entre-temps, elle apparaîtra."
      );
      setSending(false);
      setStreamingText(null);
      setStatusLabel(null);
      setSlowNotice(false);
    }, WATCHDOG_TIMEOUT_MS);
  }

  function resetWatchdog(targetId: string, assistantMessageId: string, replacingId?: string) {
    if (watchdogTimerRef.current) {
      clearTimeout(watchdogTimerRef.current);
    }
    setSlowNotice(false);
    armWatchdog(targetId, assistantMessageId, replacingId);
  }

  async function runStream(
    targetId: string,
    streamCall: (handlers: StreamHandlers) => Promise<void>,
    options: { isNewConversation: boolean; replacingId?: string }
  ) {
    setSending(true);
    setStreamingText("");
    setStatusLabel(null);
    let pendingCitations: Citation[] | null = null;
    let assistantMessageId: string | null = null;
    // Accumulateur synchrone, lu par `onCompleted`/`onServerError`. Une
    // précédente version lisait un ref synchronisé depuis `streamingText`
    // via un `useEffect` — correct tant que Groq streamait token par token
    // avec un délai naturel entre chaque, mais depuis le 2026-08-09 le
    // contenu final (déjà vérifié) arrive en un seul événement "token"
    // immédiatement suivi de "citations" puis "completed" : ces événements
    // pouvaient être traités avant que l'effet de synchronisation n'ait eu
    // l'occasion de s'exécuter, ce qui faisait lire une valeur encore vide
    // à `onCompleted` (contenu bien persisté en base, mais jamais affiché à
    // l'écran tant que la page n'était pas rechargée). Une variable de
    // fermeture simple, mise à jour de façon synchrone dans `onToken`, n'a
    // pas ce problème.
    let latestContent = "";

    const handlers: StreamHandlers = {
      onStatus: (s, messageId) => {
        setStatusLabel(STATUS_LABELS[s] ?? null);
        if (messageId && !assistantMessageId) {
          assistantMessageId = messageId;
          armWatchdog(targetId, assistantMessageId, options.replacingId);
        }
      },
      onToken: (text) => {
        latestContent += text;
        setStreamingText((prev) => (prev ?? "") + text);
        if (assistantMessageId) resetWatchdog(targetId, assistantMessageId, options.replacingId);
      },
      onRevised: (fullContent) => {
        latestContent = fullContent;
        setStreamingText(fullContent);
      },
      onCitations: (citations) => {
        pendingCitations = citations as Citation[];
      },
      onCompleted: (meta) => {
        clearWatchdog();
        assistantMessageId = meta.message_id;
        finalizeCompletedMessage(
          targetId,
          meta.message_id,
          latestContent,
          meta.documentation_level,
          pendingCitations,
          options.replacingId
        );
        setSending(false);
        setStreamingText(null);
        setStatusLabel(null);
        if (options.isNewConversation) router.push(`/c/${targetId}`);
      },
      onBlocked: (info) => {
        clearWatchdog();
        setBlockedNotice(info);
        setMessages((prev) => (options.replacingId ? prev : prev.slice(0, -1)));
        setSending(false);
        setStreamingText(null);
        setStatusLabel(null);
        if (options.isNewConversation) router.push(`/c/${targetId}`);
      },
      onServerError: (info) => {
        clearWatchdog();
        markMessageFailed(info.message_id, latestContent, options.replacingId);
        setSending(false);
        setStreamingText(null);
        setStatusLabel(null);
        if (options.isNewConversation) router.push(`/c/${targetId}`);
      },
      onNetworkError: (message) => {
        clearWatchdog();
        setErrorNotice(message);
        setSending(false);
        setStreamingText(null);
        setStatusLabel(null);
      },
    };

    try {
      await streamCall(handlers);
    } catch {
      clearWatchdog();
      setErrorNotice(
        "La connexion a été interrompue. Si la réponse a déjà été générée côté serveur, elle " +
          "apparaîtra après actualisation de la page."
      );
      setSending(false);
      setStreamingText(null);
      setStatusLabel(null);
    }
  }

  async function handleSend(content: string) {
    setBlockedNotice(null);
    setErrorNotice(null);

    let targetId = conversationId;
    const isNewConversation = !targetId;
    if (!targetId) {
      const conversation = await api.post<Conversation>("/conversations", {});
      targetId = conversation.id;
    }

    setMessages((prev) => [
      ...prev,
      {
        id: `local-${Date.now()}`,
        role: "user",
        content,
        documentation_level: null,
        citations: null,
        status: "completed",
        created_at: new Date().toISOString(),
      },
    ]);

    // Le watchdog a besoin de l'identifiant du message assistant, connu
    // seulement une fois le flux démarré côté serveur ; on l'arme dès la
    // première mise à jour de contenu (voir `onToken`) plutôt qu'ici.
    await runStream(targetId, (handlers) => sendMessageStream(targetId!, content, handlers), {
      isNewConversation,
    });
  }

  async function handleRetry(failedMessageId: string) {
    if (!conversationId) return;
    setErrorNotice(null);
    await runStream(
      conversationId,
      (handlers) => retryMessageStream(conversationId, failedMessageId, handlers),
      { isNewConversation: false, replacingId: failedMessageId }
    );
  }

  function handleFeedback(messageId: string, conversationIdValue: string, rating: "positive" | "negative") {
    setFeedbackByMessage((prev) => ({ ...prev, [messageId]: rating }));
    void api.post("/feedback", {
      conversation_id: conversationIdValue,
      message_id: messageId,
      rating,
    });
  }

  return (
    <div className="flex h-dvh w-full">
      <Sidebar activeId={conversationId ?? undefined} />

      <div className="relative flex min-w-0 flex-1 flex-col">
        <main ref={scrollContainerRef} className="flex-1 overflow-y-auto">
          <div className="mx-auto flex max-w-3xl flex-col gap-5 px-4 py-6">
            {loadingHistory && <p className="text-sm text-(--color-text-muted)">Chargement…</p>}

            {!loadingHistory && messages.length === 0 && !streamingText && (
              <div className="mt-16 text-center">
                <h1 className="text-lg font-semibold text-(--color-text)">
                  Bienvenue sur KinéAssist
                </h1>
                <p className="mx-auto mt-2 max-w-md text-sm text-(--color-text-muted)">
                  Décrivez la situation clinique en langage naturel : symptômes, contexte, facteurs
                  aggravants/soulageants, évolution, résultats d&apos;examen. L&apos;assistant vous
                  posera des questions complémentaires si besoin.
                </p>
                <p className="mx-auto mt-3 max-w-md text-xs text-(--color-text-muted)">
                  KinéAssist est une aide au raisonnement clinique : elle ne pose pas de diagnostic
                  et ne remplace ni votre examen, ni un avis médical, ni les services d&apos;urgence.
                </p>
              </div>
            )}

            {messages.map((message) => (
              <MessageBubble
                key={message.id}
                message={message}
                onOpenCitation={setActiveCitation}
                onFeedback={
                  message.role === "assistant" && conversationId && message.status !== "failed"
                    ? (rating) => handleFeedback(message.id, conversationId, rating)
                    : undefined
                }
                feedbackGiven={feedbackByMessage[message.id] ?? null}
                onRetry={message.status === "failed" ? () => void handleRetry(message.id) : undefined}
                retryDisabled={sending}
              />
            ))}

            {streamingText !== null && (
              <>
                {statusLabel && (
                  <p className="pl-11 text-xs text-(--color-text-muted)">● {statusLabel}</p>
                )}
                <MessageBubble
                  message={{
                    id: "streaming",
                    role: "assistant",
                    content: streamingText || "…",
                    documentation_level: null,
                    citations: null,
                    status: "generating",
                    created_at: new Date().toISOString(),
                  }}
                  onOpenCitation={setActiveCitation}
                />
                {slowNotice && (
                  <p className="pl-11 text-xs text-(--color-text-muted)">
                    La réponse prend plus de temps que prévu…
                  </p>
                )}
              </>
            )}

            {blockedNotice && (
              <div className="flex items-start gap-2 rounded-lg border border-(--color-danger) bg-(--color-danger-bg) px-3 py-2 text-sm text-(--color-danger)">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <p>{blockedNotice.message}</p>
              </div>
            )}
            {errorNotice && (
              <div className="flex items-start gap-2 rounded-lg border border-(--color-danger) bg-(--color-danger-bg) px-3 py-2 text-sm text-(--color-danger)">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <p>{errorNotice}</p>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </main>

        {showScrollToBottom && (
          <button
            type="button"
            onClick={scrollToBottom}
            className="absolute bottom-24 left-1/2 -translate-x-1/2 rounded-full border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-xs font-medium text-(--color-text) shadow-md hover:bg-(--color-surface-muted)"
          >
            ↓ Revenir au dernier message
          </button>
        )}

        <ChatInput onSend={(content) => void handleSend(content)} disabled={sending} />
      </div>

      <CitationPanel citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}
