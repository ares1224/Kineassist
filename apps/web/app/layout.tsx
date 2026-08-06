import type { Metadata } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";

import { AuthProvider } from "@/lib/auth-context";
import { ThemeProvider } from "@/components/theme-provider";

import "./globals.css";

export const metadata: Metadata = {
  title: "KinéAssist",
  description:
    "Assistant de raisonnement clinique pour masseurs-kinésithérapeutes — aide à la décision, jamais un diagnostic autonome.",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;

  return (
    <html lang="fr" suppressHydrationWarning>
      <body>
        <ThemeProvider nonce={nonce}>
          <AuthProvider>{children}</AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
