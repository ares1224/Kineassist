"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle } from "lucide-react";

import { ChatInput } from "@/components/chat-input";
import { CitationPanel } from "@/components/citation-panel";
import { MessageBubble } from "@/components/message-bubble";
import { Sidebar } from "@/components/sidebar";
import { api, sendMessageStream } from "@/lib/api";
import type { Citation, Conversation, ConversationDetail, Message } from "@/lib/types";

export function ChatView({ conversationId }: { conversationId: string | null }) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(Boolean(conversationId));
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [blockedNotice, setBlockedNotice] = useState<{ message: string; categories: string[] } | null>(
    null
  );
  const [errorNotice, setErrorNotice] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [feedbackByMessage, setFeedbackByMessage] = useState<Record<string, "positive" | "negative">>({});
  const bottomRef = useRef<HTMLDivElement | null>(null);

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

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingText]);

  // Suit toujours la dernière valeur affichée, pour être lue au moment de
  // l'événement "done" sans dépendre d'une closure obsolète.
  const streamingContentRef = useRef("");
  useEffect(() => {
    streamingContentRef.current = streamingText ?? "";
  }, [streamingText]);

  async function handleSend(content: string) {
    setBlockedNotice(null);
    setErrorNotice(null);

    let targetId = conversationId;
    const isNewConversation = !targetId;
    if (!targetId) {
      const conversation = await api.post<Conversation>("/conversations", {});
      targetId = conversation.id;
      // La navigation n'a lieu qu'une fois le flux terminé (voir onDone /
      // onBlocked / onError plus bas) pour ne pas démonter ce composant —
      // et donc interrompre le flux SSE en cours — en pleine génération.
    }

    setMessages((prev) => [
      ...prev,
      {
        id: `local-${Date.now()}`,
        role: "user",
        content,
        documentation_level: null,
        citations: null,
        created_at: new Date().toISOString(),
      },
    ]);

    setSending(true);
    setStreamingText("");

    await sendMessageStream(targetId, content, {
      onChunk: (text) => setStreamingText((prev) => (prev ?? "") + text),
      onRevised: (fullContent) => setStreamingText(fullContent),
      onBlocked: (info) => {
        setBlockedNotice(info);
        setMessages((prev) => prev.slice(0, -1));
        setSending(false);
        setStreamingText(null);
        if (isNewConversation && targetId) router.push(`/c/${targetId}`);
      },
      onError: (message) => {
        setErrorNotice(message);
        setSending(false);
        setStreamingText(null);
        if (isNewConversation && targetId) router.push(`/c/${targetId}`);
      },
      onDone: (meta) => {
        setMessages((prev) => [
          ...prev,
          {
            id: meta.message_id,
            role: "assistant",
            content: streamingContentRef.current,
            documentation_level: (meta.documentation_level as Message["documentation_level"]) ?? null,
            citations: (meta.citations as Citation[]) ?? null,
            created_at: new Date().toISOString(),
          },
        ]);
        setSending(false);
        setStreamingText(null);
        if (isNewConversation && targetId) router.push(`/c/${targetId}`);
      },
    });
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

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1 overflow-y-auto">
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
                  message.role === "assistant" && conversationId
                    ? (rating) => handleFeedback(message.id, conversationId, rating)
                    : undefined
                }
                feedbackGiven={feedbackByMessage[message.id] ?? null}
              />
            ))}

            {streamingText !== null && (
              <MessageBubble
                message={{
                  id: "streaming",
                  role: "assistant",
                  content: streamingText || "…",
                  documentation_level: null,
                  citations: null,
                  created_at: new Date().toISOString(),
                }}
                onOpenCitation={setActiveCitation}
              />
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

        <ChatInput onSend={(content) => void handleSend(content)} disabled={sending} />
      </div>

      <CitationPanel citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}
