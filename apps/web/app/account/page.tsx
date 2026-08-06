"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, AlertTriangle } from "lucide-react";

import { RequireAuth } from "@/components/require-auth";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function AccountPage() {
  return (
    <RequireAuth>
      <AccountContent />
    </RequireAuth>
  );
}

function AccountContent() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  async function handleDelete() {
    setDeleting(true);
    try {
      await api.delete("/auth/me");
      await logout();
      router.push("/login");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg px-4 py-10">
      <Link href="/" className="flex items-center gap-1 text-xs font-medium text-(--color-text-muted) hover:text-(--color-text)">
        <ArrowLeft className="h-3.5 w-3.5" /> Retour à la conversation
      </Link>

      <h1 className="mt-4 text-lg font-semibold">Mon compte</h1>
      <p className="text-sm text-(--color-text-muted)">
        {user?.display_name} — {user?.email}
      </p>

      <Card className="mt-8 border-(--color-danger) p-4">
        <div className="flex items-start gap-2">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-(--color-danger)" />
          <div>
            <h2 className="text-sm font-semibold text-(--color-danger)">Supprimer mon compte</h2>
            <p className="mt-1 text-xs text-(--color-text-muted)">
              Cette action supprime définitivement votre compte ainsi que toutes vos conversations
              anonymisées. Elle est irréversible.
            </p>

            {!confirming ? (
              <Button variant="danger" size="sm" className="mt-3" onClick={() => setConfirming(true)}>
                Supprimer mon compte
              </Button>
            ) : (
              <div className="mt-3 flex gap-2">
                <Button variant="danger" size="sm" disabled={deleting} onClick={handleDelete}>
                  {deleting ? "Suppression…" : "Confirmer la suppression définitive"}
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setConfirming(false)}>
                  Annuler
                </Button>
              </div>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
