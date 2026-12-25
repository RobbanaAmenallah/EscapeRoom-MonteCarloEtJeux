"""Grille de terrain immuable."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from escape_mind.core.enums import Terrain
from escape_mind.core.position import Position


@dataclass(frozen=True)
class Maze:
    """Terrain d'un labyrinthe, réel ou hypothétique.

    L'objet ne change jamais pendant une partie : toutes les copies d'un état
    partagent donc le même ``Maze``, ce qui rend les simulations rapides.
    """

    terrain: tuple[tuple[Terrain, ...], ...]
    start: Position = field(init=False)
    exit: Position = field(init=False)
    #: Ensemble des cases qui ne sont pas des murs (test d'appartenance en O(1)).
    walkable: frozenset[Position] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.terrain or len({len(row) for row in self.terrain}) != 1:
            raise ValueError("La grille doit être rectangulaire et non vide.")
        cells: dict[Terrain, list[Position]] = {terrain: [] for terrain in Terrain}
        for r, row in enumerate(self.terrain):
            for c, terrain in enumerate(row):
                cells[terrain].append(Position(r, c))
        if cells[Terrain.UNKNOWN]:
            raise ValueError("UNKNOWN est réservé aux observations.")
        if len(cells[Terrain.START]) != 1 or len(cells[Terrain.EXIT]) != 1:
            raise ValueError("Il faut exactement un départ et une sortie.")
        # La dataclass est gelée : object.__setattr__ sert à remplir les champs calculés.
        object.__setattr__(self, "start", cells[Terrain.START][0])
        object.__setattr__(self, "exit", cells[Terrain.EXIT][0])
        object.__setattr__(
            self,
            "walkable",
            frozenset(cells[Terrain.FLOOR] + cells[Terrain.START] + cells[Terrain.EXIT]),
        )

    @classmethod
    def from_floor(
        cls, rows: int, cols: int, floor: Iterable[Position], start: Position, exit_: Position
    ) -> "Maze":
        """Construit la grille à partir des cases praticables ; tout le reste est mur."""
        grid = [[Terrain.WALL] * cols for _ in range(rows)]
        for row, col in floor:
            grid[row][col] = Terrain.FLOOR
        grid[start.row][start.col] = Terrain.START
        grid[exit_.row][exit_.col] = Terrain.EXIT
        return cls(tuple(tuple(row) for row in grid))

    @property
    def rows(self) -> int:
        return len(self.terrain)

    @property
    def cols(self) -> int:
        return len(self.terrain[0])

    def in_bounds(self, position: Position) -> bool:
        return 0 <= position.row < self.rows and 0 <= position.col < self.cols

    def terrain_at(self, position: Position) -> Terrain:
        if not self.in_bounds(position):
            raise IndexError(f"Case hors de la grille : {position}")
        return self.terrain[position.row][position.col]
