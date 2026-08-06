"use client";

import { useEffect, useState } from "react";

import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { AdminUser } from "@/lib/types";

export default function UsersPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  function load() {
    void api.get<AdminUser[]>("/admin/users").then(setUsers);
  }

  useEffect(load, []);

  async function approve(id: string) {
    setBusyId(id);
    try {
      await api.post(`/admin/users/${id}/approve`);
      load();
    } finally {
      setBusyId(null);
    }
  }

  async function suspend(id: string) {
    setBusyId(id);
    try {
      await api.post(`/admin/users/${id}/suspend`);
      load();
    } finally {
      setBusyId(null);
    }
  }

  const pending = users.filter((u) => !u.is_approved);
  const approved = users.filter((u) => u.is_approved);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <div>
        <h1 className="text-lg font-semibold">Comptes en attente de validation</h1>
        <p className="text-sm text-(--color-text-muted)">
          Chaque nouveau compte kinésithérapeute doit être validé manuellement avant tout accès.
        </p>
        <Card className="mt-3 divide-y divide-(--color-border)">
          {pending.map((u) => (
            <div key={u.id} className="flex items-center justify-between gap-3 p-3 text-sm">
              <div>
                <p className="font-medium">{u.display_name}</p>
                <p className="text-xs text-(--color-text-muted)">{u.email}</p>
              </div>
              <Button size="sm" onClick={() => approve(u.id)} disabled={busyId === u.id}>
                Approuver
              </Button>
            </div>
          ))}
          {pending.length === 0 && (
            <p className="p-3 text-sm text-(--color-text-muted)">Aucune demande en attente.</p>
          )}
        </Card>
      </div>

      <div>
        <h2 className="text-lg font-semibold">Comptes actifs</h2>
        <Card className="mt-3 divide-y divide-(--color-border)">
          {approved.map((u) => (
            <div key={u.id} className="flex items-center justify-between gap-3 p-3 text-sm">
              <div>
                <p className="font-medium">
                  {u.display_name} {u.role === "admin" && <Badge tone="info">admin</Badge>}
                </p>
                <p className="text-xs text-(--color-text-muted)">{u.email}</p>
              </div>
              {u.is_active ? (
                <Button size="sm" variant="danger" onClick={() => suspend(u.id)} disabled={busyId === u.id}>
                  Suspendre
                </Button>
              ) : (
                <Badge tone="danger">Suspendu</Badge>
              )}
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
