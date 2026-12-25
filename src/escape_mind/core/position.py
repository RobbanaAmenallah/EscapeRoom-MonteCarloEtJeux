"""Coordonnées ``(row, col)`` utilisées dans tout le projet."""

from functools import lru_cache
from typing import NamedTuple


class Position(NamedTuple):
    """Case de la grille. ``row`` augmente vers le bas, ``col`` vers la droite."""

    row: int
    col: int

    def shifted(self, d_row: int, d_col: int) -> "Position":
        return Position(self.row + d_row, self.col + d_col)

    def manhattan(self, other: "Position") -> int:
        return abs(self.row - other.row) + abs(self.col - other.col)


#: Haut, bas, gauche, droite : l'ordre est fixe pour garantir la reproductibilité.
DIRECTIONS: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@lru_cache(maxsize=None)
def neighbours(position: Position) -> tuple[Position, ...]:
    """Quatre voisins, dans l'ordre de ``DIRECTIONS``, sans vérifier les limites.

    Le cache évite de recréer ces objets des millions de fois pendant les simulations.
    """
    row, col = position
    return (
        Position(row - 1, col), Position(row + 1, col),
        Position(row, col - 1), Position(row, col + 1),
    )


@lru_cache(maxsize=None)
def square_around(center: Position, radius: int) -> tuple[Position, ...]:
    """Carré de rayon ``radius``, dans l'ordre de lecture, sans vérifier les limites."""
    steps = range(-radius, radius + 1)
    return tuple(center.shifted(d_row, d_col) for d_row in steps for d_col in steps)
