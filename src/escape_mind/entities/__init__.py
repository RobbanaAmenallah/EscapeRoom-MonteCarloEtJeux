"""Éléments interactifs, tous immuables.

Une case contient au plus une entité fixe (``Entity``). Les ennemis sont mobiles
et stockés à part : ils peuvent donc survoler une case déjà occupée.
"""

from escape_mind.entities.door import Door
from escape_mind.entities.enemy import Enemy
from escape_mind.entities.items import EnergyBonus, Key
from escape_mind.entities.trap import HazardZone, HiddenObstacle, Trap

Entity = Key | EnergyBonus | Door | Trap | HiddenObstacle | HazardZone

__all__ = [
    "Door", "Enemy", "EnergyBonus", "Entity", "HazardZone", "HiddenObstacle", "Key", "Trap",
]
