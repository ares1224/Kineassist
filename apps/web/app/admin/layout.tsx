"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react";

import { RequireAuth } from "@/components/require-auth";
import { ThemeToggle } from "@/components/theme-toggle";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/admin/documents", label: "Documents" },
  { href: "/admin/sources", label: "Organismes" },
  { href: "/admin/sources/discover", label: "Découverte PubMed" },
  { href: "/admin/sources/domains", label: "Domaines de confiance" },
  { href: "/admin/test-query", label: "Test de recherche" },
  { href: "/admin/users", label: "Comptes kinés" },
];

export default function AdminLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  // Le préfixe le plus long qui matche évite qu'un lien parent (ex.
  // /admin/sources) reste actif en même temps qu'un lien enfant plus
  // spécifique (ex. /admin/sources/discover).
  const activeHref = pathname
    ? NAV.map((item) => item.href)
        .filter((href) => pathname === href || pathname.startsWith(`${href}/`))
        .sort((a, b) => b.length - a.length)[0]
    : undefined;

  return (
    <RequireAuth adminOnly>
      <div className="flex h-dvh flex-col">
        <header className="flex items-center justify-between border-b border-(--color-border) bg-(--color-surface) px-4 py-3">
          <div className="flex items-center gap-4">
            <Link
              href="/"
              className="flex items-center gap-1 text-xs font-medium text-(--color-text-muted) hover:text-(--color-text)"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Retour à la conversation
            </Link>
            <span className="text-sm font-semibold text-(--color-primary)">
              KinéAssist — Administration
            </span>
          </div>
          <ThemeToggle />
        </header>

        <nav className="flex gap-1 border-b border-(--color-border) bg-(--color-surface) px-4">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "border-b-2 px-3 py-2 text-sm text-(--color-text-muted) hover:text-(--color-text)",
                item.href === activeHref
                  ? "border-(--color-primary) font-medium text-(--color-text)"
                  : "border-transparent"
              )}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <main className="flex-1 overflow-y-auto bg-(--color-bg) p-6">{children}</main>
      </div>
    </RequireAuth>
  );
}
