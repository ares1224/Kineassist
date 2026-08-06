import nextCoreWebVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

const eslintConfig = [
  ...nextCoreWebVitals,
  ...nextTypescript,
  {
    ignores: ["node_modules/**", ".next/**", "playwright-report/**", "test-results/**"],
  },
  {
    rules: {
      // Ce MVP utilise le classique "fetch-on-mount" (useEffect + setState)
      // plutôt qu'une librairie de fetching dédiée (SWR/React Query) — un
      // choix documenté dans le README pour rester simple. Cette règle
      // (nouvelle dans ce jeu de règles) marque aussi le pattern standard
      // "mounted flag" (ex. components/theme-toggle.tsx) comme un faux positif.
      "react-hooks/set-state-in-effect": "off",
    },
  },
];

export default eslintConfig;
