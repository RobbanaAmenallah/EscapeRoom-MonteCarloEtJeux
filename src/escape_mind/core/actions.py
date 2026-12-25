"""Actions du joueur, identiques pour un humain, un agent ou une simulation."""

from enum import Enum


class Action(Enum):
    MOVE_UP = "move_up"
    MOVE_DOWN = "move_down"
    MOVE_LEFT = "move_left"
    MOVE_RIGHT = "move_right"
    INSPECT = "inspect"
    WAIT = "wait"


#: Déplacement ``(d_row, d_col)`` associé à chaque action de mouvement.
MOVE_DELTAS: dict[Action, tuple[int, int]] = {
    Action.MOVE_UP: (-1, 0),
    Action.MOVE_DOWN: (1, 0),
    Action.MOVE_LEFT: (0, -1),
    Action.MOVE_RIGHT: (0, 1),
}
