from enum import Enum as PyEnum
from typing import TypeVar

from sqlalchemy import Enum as SAEnum

E = TypeVar("E", bound=PyEnum)


def pg_enum(enum_cls: type[E], name: str) -> SAEnum:
    """SQLAlchemy Enum type stored by member *value* (not member *name*).

    Sans `values_callable`, SQLAlchemy sérialise les `enum.Enum` par leur
    nom Python (ex. "ADMIN") plutôt que leur valeur (ex. "admin"), ce qui
    ne correspond pas aux libellés créés côté PostgreSQL par les migrations
    Alembic (voir `alembic/versions/0001_initial.py`, qui utilise les
    valeurs en minuscules) ni au reste du code (schémas Pydantic, logique
    métier) qui manipule systématiquement `.value`.
    """
    return SAEnum(enum_cls, name=name, values_callable=lambda x: [e.value for e in x])
