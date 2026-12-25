"""Ligne de vue sur la grille.

Les murs et les portes verrouillées arrêtent le regard. Les obstacles cachés ne
l'arrêtent jamais : sinon, une case anormalement masquée trahirait leur présence.
"""

from functools import lru_cache

from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position, square_around
from escape_mind.entities import Door

_Offset = tuple[int, int]


@lru_cache(maxsize=None)
def _ray(d_row: int, d_col: int) -> tuple[_Offset, ...]:
    """Cases traversées de (0, 0) à (d_row, d_col), origine et arrivée comprises (Bresenham)."""
    row = col = 0
    step_row = 1 if d_row > 0 else -1
    step_col = 1 if d_col > 0 else -1
    abs_row, abs_col = abs(d_row), abs(d_col)
    error = abs_col - abs_row
    cells = [(0, 0)]
    while (row, col) != (d_row, d_col):
        doubled = 2 * error
        if doubled > -abs_row:
            error -= abs_row
            col += step_col
        if doubled < abs_col:
            error += abs_col
            row += step_row
        cells.append((row, col))
    return tuple(cells)


def is_opaque(state: GameState, position: Position) -> bool:
    if position not in state.maze.walkable:
        return True
    entity = state.entities.get(position)
    return isinstance(entity, Door) and not entity.is_open


def _ray_is_clear(state: GameState, origin: Position, target: Position) -> bool:
    ray = _ray(target.row - origin.row, target.col - origin.col)
    for (row, col), (next_row, next_col) in zip(ray, ray[1:]):
        if (row, col) != (0, 0) and is_opaque(state, origin.shifted(row, col)):
            return False
        # Pas de regard en diagonale entre deux murs qui se touchent par un coin.
        if row != next_row and col != next_col:
            if is_opaque(state, origin.shifted(row, next_col)) and is_opaque(
                state, origin.shifted(next_row, col)
            ):
                return False
    return True


def has_line_of_sight(state: GameState, a: Position, b: Position) -> bool:
    """Vrai si ``a`` et ``b`` se voient. La relation est symétrique."""
    return _ray_is_clear(state, a, b) or _ray_is_clear(state, b, a)


def cells_in_sight(state: GameState, origin: Position, radius: int) -> tuple[Position, ...]:
    """Cases visibles dans le carré de rayon ``radius``, dans l'ordre de lecture.

    Un mur visible fait partie du résultat : c'est ce qui se trouve derrière qui est masqué.
    """
    return tuple(
        target
        for target in square_around(origin, radius)
        if state.maze.in_bounds(target) and has_line_of_sight(state, origin, target)
    )
