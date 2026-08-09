"""Prompt système versionné (section 16 du cahier des charges Groq) — chargé
depuis `apps/api/app/prompts/kineassist_groq_v3.txt`, non modifiable par
l'utilisateur final.

Toute évolution du contenu clinique/sécurité de ce prompt doit passer par un
nouveau fichier `kineassist_groq_vN.txt` et incrémenter
`SYSTEM_PROMPT_VERSION`, qui est journalisée dans `retrieval_events` pour
permettre l'audit et la reproductibilité des évaluations.
"""

from __future__ import annotations

from pathlib import Path

# v4.0.0 (2026-08-09) : remplace le gabarit numéroté systématique
# ("1. Informations rapportées / 2. Hypothèses / 3. Sources / 4. Incertitudes
# / 5. Réorientation") par une consigne de style — paragraphes courts,
# titres naturels seulement quand utiles, gras/listes/tableaux avec
# parcimonie, transitions naturelles — sans réduire la richesse clinique ni
# la longueur. Le contenu ne change pas, seule la présentation.
SYSTEM_PROMPT_VERSION = "v4.0.0"

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "kineassist_groq_v3.txt"

SYSTEM_PROMPT = _PROMPT_PATH.read_text(encoding="utf-8").strip()
