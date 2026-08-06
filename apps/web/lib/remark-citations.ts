import { findAndReplace } from "mdast-util-find-and-replace";
import type { Root } from "mdast";

/**
 * Transforme les marqueurs de citation `[1]`, `[2]`... émis par le modèle en
 * noeuds `citation` dédiés, rendus ensuite comme des puces cliquables par
 * `MessageBubble` (voir section 14 : chaque citation ouvre un panneau).
 *
 * Le noeud produit n'appartient pas à l'union `PhrasingContent` de mdast
 * (c'est un type personnalisé résolu par remark-rehype via `hName` /
 * `hProperties`), d'où le cast : il s'agit d'un usage documenté de
 * `mdast-util-find-and-replace` pour des noeuds non standards.
 */
type CitationReplace = (match: string, refStr: string) => unknown;

const buildCitationNode: CitationReplace = (_match, refStr) => ({
  type: "citation",
  data: {
    hName: "citation",
    hProperties: { ref: Number(refStr) },
  },
});

export function remarkCitations() {
  return (tree: Root) => {
    findAndReplace(tree, [[/\[(\d{1,2})\]/g, buildCitationNode as never]]);
  };
}
