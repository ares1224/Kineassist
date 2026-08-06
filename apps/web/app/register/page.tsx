"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";

export default function RegisterPage() {
  const [form, setForm] = useState({ displayName: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.post<{ message: string }>("/auth/register", {
        display_name: form.displayName,
        email: form.email,
        password: form.password,
      });
      setSuccess(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-(--color-bg) p-4">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-lg font-semibold text-(--color-primary)">KinéAssist</h1>
        <p className="mt-1 text-sm text-(--color-text-muted)">
          Créer un compte kinésithérapeute. Votre compte devra être validé manuellement par un
          administrateur avant tout accès.
        </p>

        {success ? (
          <p className="mt-6 rounded-lg border border-(--color-success) bg-(--color-success-bg) p-3 text-sm text-(--color-success)">
            {success}
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-3">
            <div>
              <label htmlFor="displayName" className="mb-1 block text-xs font-medium text-(--color-text)">
                Nom affiché
              </label>
              <Input
                id="displayName"
                required
                value={form.displayName}
                onChange={(e) => setForm((f) => ({ ...f, displayName: e.target.value }))}
              />
            </div>
            <div>
              <label htmlFor="email" className="mb-1 block text-xs font-medium text-(--color-text)">
                E-mail professionnel
              </label>
              <Input
                id="email"
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-xs font-medium text-(--color-text)">
                Mot de passe (10 caractères minimum)
              </label>
              <Input
                id="password"
                type="password"
                minLength={10}
                required
                value={form.password}
                onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              />
            </div>

            {error && <p className="text-sm text-(--color-danger)">{error}</p>}

            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Création…" : "Créer mon compte"}
            </Button>
          </form>
        )}

        <p className="mt-4 text-center text-xs text-(--color-text-muted)">
          <Link href="/login" className="font-medium text-(--color-accent) hover:underline">
            Retour à la connexion
          </Link>
        </p>
      </Card>
    </div>
  );
}
