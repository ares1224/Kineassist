"""Chargement du catalogue de requêtes versionné (section 15/35).

Les requêtes vivent dans des fichiers YAML plutôt qu'en base : elles font
partie du code (revue, historique Git), pas d'un état applicatif mutable.

Deux structures sont supportées pour un même appelant (`load_specialty_queries`) :
- un fichier unique `<specialty>.yml` (ex. `neurology.yml`) ;
- un répertoire `<specialty>/` contenant plusieurs fichiers thématiques
  (ex. `vestibular/bppv.yml`, `vestibular/pppd.yml`...) — utilisé quand le
  nombre de requêtes justifie de les séparer par pathologie/test/intervention
  plutôt que de tout empiler dans un seul fichier (section 35).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from app.source_acquisition.query_catalog.models import QueryCatalogEntry

_CATALOG_DIR = Path(__file__).parent

KNOWN_SPECIALTIES = ("vestibular", "neurology", "musculoskeletal")


def _load_yaml_file(path: Path, fallback_specialty: str) -> list[QueryCatalogEntry]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    file_specialty = data.get("specialty", fallback_specialty)
    return [QueryCatalogEntry(specialty=file_specialty, **entry) for entry in data.get("queries", [])]


def load_specialty_queries(specialty: str) -> list[QueryCatalogEntry]:
    dir_path = _CATALOG_DIR / specialty
    if dir_path.is_dir():
        entries: list[QueryCatalogEntry] = []
        for yml_file in sorted(dir_path.glob("*.yml")):
            entries.extend(_load_yaml_file(yml_file, specialty))
        return entries

    file_path = _CATALOG_DIR / f"{specialty}.yml"
    if file_path.exists():
        return _load_yaml_file(file_path, specialty)

    return []


def load_all_queries(specialty: str | None = None) -> list[QueryCatalogEntry]:
    specialties = [specialty] if specialty and specialty != "all" else list(KNOWN_SPECIALTIES)
    entries: list[QueryCatalogEntry] = []
    for s in specialties:
        entries.extend(load_specialty_queries(s))
    # Priorité vestibulaire (section 2/12) : à priorité numérique égale,
    # l'ordre de la liste préserve `KNOWN_SPECIALTIES` (vestibulaire d'abord).
    return sorted(entries, key=lambda e: (e.priority, KNOWN_SPECIALTIES.index(e.specialty)))


def get_query(query_id: str) -> QueryCatalogEntry | None:
    for entry in load_all_queries():
        if entry.id == query_id:
            return entry
    return None
