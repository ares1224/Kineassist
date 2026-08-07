"use client";

import { Component, type ReactNode } from "react";

interface Props {
  /** Texte brut à afficher si le rendu Markdown échoue — jamais un message vide. */
  fallbackText: string;
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

/**
 * Filet de sécurité pour le rendu Markdown (section 35) : une erreur de
 * parsing/rendu ne doit jamais rendre un message assistant invisible. Un
 * composant fonctionnel ne peut pas intercepter une erreur de rendu de ses
 * enfants (`try/catch` ne s'applique pas au rendu React) — une classe avec
 * `getDerivedStateFromError` est la seule façon fiable de le faire.
 */
export class MarkdownErrorBoundary extends Component<Props, State> {
  override state: State = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  override render() {
    if (this.state.hasError) {
      // Texte échappé automatiquement par React (contenu, pas HTML injecté) :
      // toujours lisible, jamais de contenu manquant.
      return <p className="whitespace-pre-wrap">{this.props.fallbackText}</p>;
    }
    return this.props.children;
  }
}
