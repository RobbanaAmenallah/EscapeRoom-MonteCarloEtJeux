"""Événements publics produits par une transition."""

from enum import Enum
from typing import NamedTuple

from escape_mind.core.position import Position


class EventType(Enum):
    MOVED = "moved"
    WAITED = "waited"
    INSPECTED = "inspected"
    BLOCKED_BY_WALL = "blocked_by_wall"
    BLOCKED_BY_DOOR = "blocked_by_door"
    BLOCKED_BY_OBSTACLE = "blocked_by_obstacle"
    DOOR_OPENED = "door_opened"
    DOOR_SEALED = "door_sealed"
    KEY_COLLECTED = "key_collected"
    BONUS_COLLECTED = "bonus_collected"
    TRAP_TRIGGERED = "trap_triggered"
    TRAP_REVEALED = "trap_revealed"
    OBSTACLE_REVEALED = "obstacle_revealed"
    HAZARD_DAMAGE = "hazard_damage"
    ENEMY_CONTACT = "enemy_contact"
    VICTORY = "victory"
    DEFEAT = "defeat"
    TURN_LIMIT = "turn_limit"


#: Événements signalant qu'une tentative de déplacement a échoué.
BLOCKING_EVENTS = frozenset(
    {EventType.BLOCKED_BY_WALL, EventType.BLOCKED_BY_DOOR, EventType.BLOCKED_BY_OBSTACLE}
)


class GameEvent(NamedTuple):
    """Fait perceptible par le joueur.

    Règle importante : un piège probabiliste qui ne se déclenche pas ne produit
    AUCUN événement, sinon il trahirait sa présence.
    """

    type: EventType
    position: Position
    amount: int = 0
    key_id: str | None = None
