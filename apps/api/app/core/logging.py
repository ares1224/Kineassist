"""Journalisation technique uniquement (section 4/21) : jamais de contenu clinique.

Toute fonction de ce module doit recevoir des identifiants techniques,
des catégories, des durées ou des codes — jamais le texte d'un message,
d'une conversation ou d'un document clinique.
"""

import logging
import sys

logger = logging.getLogger("kineassist")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter('{"ts":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}')
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def log_event(event: str, **fields: object) -> None:
    safe_fields = ", ".join(f"{k}={v}" for k, v in fields.items())
    logger.info("%s | %s", event, safe_fields)
