"use client";

import { ChatView } from "@/components/chat-view";
import { RequireAuth } from "@/components/require-auth";

export default function HomePage() {
  return (
    <RequireAuth>
      <ChatView conversationId={null} />
    </RequireAuth>
  );
}
