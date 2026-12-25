"""Ennemis mobiles. Leur règle de déplacement se trouve dans ``core/transition.py``."""

from typing import NamedTuple

from escape_mind.core.enums import EntityType
from escape_mind.core.position import Position


class Enemy(NamedTuple):
    """Immuable. ``cooldown`` : nombre de tours pendant lesquels l'ennemi reste étourdi.

    ``NamedTuple`` plutôt que dataclass : un ennemi est recréé à chaque tour simulé.
    """

    enemy_id: int
    position: Position
    cooldown: int = 0

    @property
    def entity_type(self) -> EntityType:
        return EntityType.ENEMY
