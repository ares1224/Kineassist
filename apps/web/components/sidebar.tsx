"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Check, LogOut, Pencil, Plus, Search, Settings, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/theme-toggle";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { cn, formatRelativeDate } from "@/lib/utils";
import type { Conversation } from "@/lib/types";

export function Sidebar({ activeId }: { activeId?: string }) {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [search, setSearch] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(query?: string) {
    try {
      const list = await api.get<Conversation[]>(
        `/conversations${query ? `?search=${encodeURIComponent(query)}` : ""}`
      );
      setConversations(list);
    } catch (err) {
      if (!(err instanceof ApiError)) throw err;
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    const handle = setTimeout(() => void load(search || undefined), 250);
    return () => clearTimeout(handle);
  }, [search]);

  async function handleNewConversation() {
    const conversation = await api.post<Conversation>("/conversations", {});
    setConversations((prev) => [conversation, ...prev]);
    router.push(`/c/${conversation.id}`);
  }

  async function handleDelete(id: string) {
    if (!confirm("Supprimer définitivement cette conversation et ses messages anonymisés ?")) return;
    await api.delete(`/conversations/${id}`);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) router.push("/");
  }

  async function commitRename(id: string) {
    if (editingTitle.trim()) {
      const updated = await api.patch<Conversation>(`/conversations/${id}`, { title: editingTitle.trim() });
      setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)));
    }
    setEditingId(null);
  }

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-(--color-border) bg-(--color-surface)">
      <div className="flex items-center justify-between gap-2 border-b border-(--color-border) p-3">
        <Link href="/" className="text-sm font-semibold tracking-tight text-(--color-primary)">
          KinéAssist
        </Link>
        <ThemeToggle />
      </div>

      <div className="p-3">
        <Button onClick={handleNewConversation} className="w-full" size="md">
          <Plus className="h-4 w-4" /> Nouvelle conversation
        </Button>
      </div>

      <div className="px-3 pb-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-(--color-text-muted)" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher une conversation"
            className="pl-8"
            aria-label="Rechercher dans les titres de conversations"
          />
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-2 pb-2" aria-label="Conversations">
        {loading && <p className="px-2 py-4 text-xs text-(--color-text-muted)">Chargement…</p>}
        {!loading && conversations.length === 0 && (
          <p className="px-2 py-4 text-xs text-(--color-text-muted)">Aucune conversation pour le moment.</p>
        )}
        <ul className="space-y-0.5">
          {conversations.map((c) => (
            <li key={c.id} className="group relative">
              {editingId === c.id ? (
                <div className="flex items-center gap-1 rounded-lg bg-(--color-surface-muted) p-1.5">
                  <Input
                    autoFocus
                    value={editingTitle}
                    onChange={(e) => setEditingTitle(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void commitRename(c.id);
                      if (e.key === "Escape") setEditingId(null);
                    }}
                    className="h-7 text-xs"
                  />
                  <button onClick={() => void commitRename(c.id)} aria-label="Valider" className="p-1 text-(--color-success)">
                    <Check className="h-3.5 w-3.5" />
                  </button>
                  <button onClick={() => setEditingId(null)} aria-label="Annuler" className="p-1 text-(--color-text-muted)">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <Link
                  href={`/c/${c.id}`}
                  className={cn(
                    "flex flex-col rounded-lg px-2.5 py-2 text-sm hover:bg-(--color-surface-muted)",
                    activeId === c.id && "bg-(--color-surface-muted) font-medium"
                  )}
                >
                  <span className="truncate pr-12">{c.title}</span>
                  <span className="text-[11px] text-(--color-text-muted)">
                    {formatRelativeDate(c.updated_at)}
                  </span>
                </Link>
              )}

              {editingId !== c.id && (
                <div className="absolute right-1.5 top-1.5 hidden items-center gap-0.5 rounded-md bg-(--color-surface) group-hover:flex">
                  <button
                    onClick={() => {
                      setEditingId(c.id);
                      setEditingTitle(c.title);
                    }}
                    aria-label="Renommer la conversation"
                    className="rounded p-1 text-(--color-text-muted) hover:text-(--color-text)"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => void handleDelete(c.id)}
                    aria-label="Supprimer la conversation"
                    className="rounded p-1 text-(--color-text-muted) hover:text-(--color-danger)"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </nav>

      <div className="border-t border-(--color-border) p-3">
        {user?.role === "admin" && (
          <Link
            href="/admin"
            className="mb-2 flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-(--color-text-muted) hover:bg-(--color-surface-muted) hover:text-(--color-text)"
          >
            <Settings className="h-4 w-4" /> Administration
          </Link>
        )}
        <div className="flex items-center justify-between gap-2 px-2">
          <Link href="/account" className="min-w-0 hover:opacity-80">
            <p className="truncate text-sm font-medium">{user?.display_name}</p>
            <p className="truncate text-xs text-(--color-text-muted)">{user?.email}</p>
          </Link>
          <button
            onClick={() => {
              void logout();
              router.push("/login");
            }}
            aria-label="Se déconnecter"
            className="rounded p-1.5 text-(--color-text-muted) hover:bg-(--color-surface-muted) hover:text-(--color-text)"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}
