"""Prompt système versionné (section 16 du cahier des charges Groq) — chargé
depuis `apps/api/app/prompts/kineassist_groq_v2.txt`, non modifiable par
l'utilisateur final.

Toute évolution du contenu clinique/sécurité de ce prompt doit passer par un
nouveau fichier `kineassist_groq_vN.txt` et incrémenter
`SYSTEM_PROMPT_VERSION`, qui est journalisée dans `retrieval_events` pour
permettre l'audit et la reproductibilité des évaluations.
"""

from __future__ import annotations

from pathlib import Path

SYSTEM_PROMPT_VERSION = "v3.0.0"

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "kineassist_groq_v2.txt"

SYSTEM_PROMPT = _PROMPT_PATH.read_text(encoding="utf-8").strip()
