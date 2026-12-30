"""Énumérations partagées par tout le projet."""

from enum import Enum


class Difficulty(Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    #: Mode à part : trois passages, un seul choix (``generation/three_doors.py``).
    THREE_DOORS = "three_doors"


#: Niveaux classiques, du plus simple au plus dur.
LEVELS = (Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD)


class Terrain(Enum):
    """Nature du sol d'une case.

    ``UNKNOWN`` n'apparaît que dans les observations, jamais dans un vrai ``Maze``.
    """

    WALL = "wall"
    FLOOR = "floor"
    START = "start"
    EXIT = "exit"
    UNKNOWN = "unknown"


class EntityType(Enum):
    """Nature d'un élément interactif posé sur une case."""

    KEY = "key"
    LOCKED_DOOR = "locked_door"
    OPEN_DOOR = "open_door"
    TRAP = "trap"
    HIDDEN_OBSTACLE = "hidden_obstacle"
    ENEMY = "enemy"
    ENERGY_BONUS = "energy_bonus"
    HAZARD_ZONE = "hazard_zone"


class TrapKind(Enum):
    ENERGY = "energy"
    PROBABILISTIC = "probabilistic"
    SINGLE_USE = "single_use"


class Visibility(Enum):
    """Les trois niveaux de connaissance du brouillard de guerre."""

    UNKNOWN = "unknown"
    VISIBLE = "visible"
    REMEMBERED = "remembered"


class GameStatus(Enum):
    RUNNING = "running"
    VICTORY = "victory"
    DEFEAT = "defeat"


class DefeatCause(Enum):
    """Origine de la dernière perte d'énergie, ou limite de tours."""

    EXHAUSTION = "exhaustion"
    TRAP = "trap"
    ENEMY = "enemy"
    HAZARD = "hazard"
    TURN_LIMIT = "turn_limit"
