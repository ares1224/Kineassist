"use client";

import { use } from "react";

import { ChatView } from "@/components/chat-view";
import { RequireAuth } from "@/components/require-auth";

export default function ConversationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RequireAuth>
      <ChatView conversationId={id} />
    </RequireAuth>
  );
}
