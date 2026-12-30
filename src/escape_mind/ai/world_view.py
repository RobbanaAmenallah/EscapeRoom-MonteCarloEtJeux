"""Calculs mis en cache pour UN monde hypothétique : champ de vision et trajets restants."""

from collections import deque
from functools import lru_cache
from types import SimpleNamespace

from escape_mind.core.game_state import GameState
from escape_mind.core.observation import Observation
from escape_mind.core.enums import Terrain
from escape_mind.core.position import Position, neighbours, square_around
from escape_mind.core.visibility import has_line_of_sight
from escape_mind.entities import Door, HiddenObstacle, Key


@lru_cache(maxsize=200_000)
def _visible_offsets(open_cells: tuple[bool, ...], radius: int) -> tuple[Position, ...]:
    """Cases en vue pour un voisinage donné, calculées avec la règle du moteur.

    Le résultat ne dépend que des cases dégagées autour du personnage : les mêmes motifs
    reviennent sans cesse, d'où le cache.
    """
    origin = Position(0, 0)
    square = square_around(origin, radius)
    walkable = {cell for cell, is_open in zip(square, open_cells) if is_open}
    patch = SimpleNamespace(maze=SimpleNamespace(walkable=walkable), entities={})
    return tuple(cell for cell in square if has_line_of_sight(patch, origin, cell))


class WorldView:
    def __init__(self, world: GameState, seen: frozenset[Position]) -> None:
        self.maze = world.maze
        self.size = (world.maze.rows, world.maze.cols)
        #: Cases connues de l'agent au moment de la décision réelle.
        self.seen_at_root = seen
        self._radius = world.config.vision_radius
        self._doors = [p for p, e in world.entities.items() if isinstance(e, Door)]
        self._keys = {e.key_id: p for p, e in world.entities.items() if isinstance(e, Key)}
        self._blocked = {p for p, e in world.entities.items() if isinstance(e, HiddenObstacle)}
        self._sight: dict[tuple, frozenset[Position]] = {}
        self._maps: dict[Position, dict[Position, int]] = {}
        from_start = self.distances_to(self.maze.start)
        self._doors.sort(key=lambda door: from_start.get(door, 0))

    def cells_in_sight(self, state: GameState) -> frozenset[Position]:
        """Même résultat que ``visibility.cells_in_sight``, mais mémorisé."""
        origin, entities = state.player.position, state.entities
        closed = tuple(door for door in self._doors if not entities[door].is_open)
        key = (origin, closed)
        cells = self._sight.get(key)
        if cells is None:
            walkable = self.maze.walkable
            pattern = tuple(
                cell in walkable and cell not in closed
                for cell in square_around(origin, self._radius)
            )
            cells = self._sight[key] = frozenset(
                position
                for offset in _visible_offsets(pattern, self._radius)
                if self.maze.in_bounds(position := origin.shifted(*offset))
            )
        return cells

    # --- Trajet restant : utilise la carte SUPPOSÉE de ce monde ------------------

    def distances_to(self, target: Position) -> dict[Position, int]:
        """Parcours en largeur, portes supposées franchissables."""
        if target not in self._maps:
            distances = {target: 0}
            queue = deque([target])
            while queue:
                cell = queue.popleft()
                for other in neighbours(cell):
                    if (
                        other in self.maze.walkable and other not in distances
                        and other not in self._blocked
                    ):
                        distances[other] = distances[cell] + 1
                        queue.append(other)
            self._maps[target] = distances
        return self._maps[target]

    def objectives(self, state: GameState) -> list[Position]:
        """Étapes restantes : pour chaque porte fermée, sa clé puis la porte ; enfin la sortie."""
        stops = []
        if state.config.three_doors:  # aucune porte n'est obligatoire
            return [self.maze.exit]
        for door in self._doors:
            entity = state.entities[door]
            if not entity.is_open:
                if entity.key_id not in state.player.keys and entity.key_id in self._keys:
                    stops.append(self._keys[entity.key_id])
                stops.append(door)
        return [*stops, self.maze.exit]

    def remaining_route(self, state: GameState) -> int | None:
        """Nombre minimal de déplacements jusqu'à la sortie, ou ``None`` si elle est isolée."""
        position, total = state.player.position, 0
        for stop in self.objectives(state):
            distance = self.distances_to(stop).get(position)
            if distance is None:
                return None
            position, total = stop, total + distance
        return total


def seen_cells(observation: Observation) -> frozenset[Position]:
    return frozenset(
        Position(r, c)
        for r, row in enumerate(observation.tiles)
        for c, tile in enumerate(row)
        if tile.terrain is not Terrain.UNKNOWN
    )
