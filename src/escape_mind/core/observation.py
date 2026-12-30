"""Ce que le joueur, humain ou agent, a le droit de savoir.

``PlayerMemory`` accumule les découvertes au fil des tours ; ``Observation`` en est
une photographie entièrement immuable, sans aucun lien vers l'état réel.
"""

from dataclasses import dataclass, replace

from escape_mind.config import GameConfig
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.enums import DefeatCause, GameStatus, Terrain, Visibility
from escape_mind.core.events import EventType, GameEvent
from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position
from escape_mind.core.transition import is_known_blocker
from escape_mind.core.visibility import cells_in_sight
from escape_mind.entities import Enemy, Entity, HiddenObstacle, Trap


@dataclass(frozen=True, slots=True)
class TileObservation:
    """Connaissance d'une case.

    ``entity is None`` ne signifie pas que la case est sûre : elle peut cacher un piège
    ou un obstacle, sauf si ``inspected`` est vrai. ``visited`` exclut un obstacle.
    """

    terrain: Terrain = Terrain.UNKNOWN
    visibility: Visibility = Visibility.UNKNOWN
    entity: Entity | None = None
    visited: bool = False
    inspected: bool = False
    last_seen_turn: int | None = None


UNKNOWN_TILE = TileObservation()


@dataclass(frozen=True, slots=True)
class EnemyObservation:
    """Ennemi en vue, ou dernière position observée si ``visible`` est faux."""

    enemy: Enemy
    last_seen_turn: int
    visible: bool


@dataclass(frozen=True, slots=True)
class Observation:
    position: Position
    energy: int
    max_energy: int
    keys: tuple[str, ...]
    turn: int
    moves: int
    traps_triggered: int
    status: GameStatus
    defeat_cause: DefeatCause | None
    tiles: tuple[tuple[TileObservation, ...], ...]
    enemies: tuple[EnemyObservation, ...]
    events: tuple[GameEvent, ...]
    available_actions: tuple[Action, ...]
    #: Règles publiques, dont le nombre exact de chaque élément. Aucune graine.
    rules: GameConfig

    @property
    def rows(self) -> int:
        return len(self.tiles)

    @property
    def cols(self) -> int:
        return len(self.tiles[0])

    @property
    def is_terminal(self) -> bool:
        return self.status is not GameStatus.RUNNING

    def in_bounds(self, position: Position) -> bool:
        return 0 <= position.row < self.rows and 0 <= position.col < self.cols

    def tile_at(self, position: Position) -> TileObservation:
        if not self.in_bounds(position):
            raise IndexError(f"Case hors de la grille : {position}")
        return self.tiles[position.row][position.col]

    def find_terrain(self, terrain: Terrain) -> tuple[Position, ...]:
        """Cases connues d'un terrain donné, par exemple ``Terrain.EXIT``."""
        return tuple(
            Position(r, c)
            for r, row in enumerate(self.tiles)
            for c, tile in enumerate(row)
            if tile.terrain is terrain
        )


def known_entity(entity: Entity | None) -> Entity | None:
    """Filtre de sécurité : un piège ou obstacle non révélé est remplacé par ``None``."""
    if isinstance(entity, (Trap, HiddenObstacle)) and not entity.revealed:
        return None
    return entity


class PlayerMemory:
    """Mémoire du joueur. Une case hors de vue garde son dernier aspect observé."""

    def __init__(self, rows: int, cols: int) -> None:
        self._tiles = [[UNKNOWN_TILE] * cols for _ in range(rows)]
        self._visible: tuple[Position, ...] = ()
        self._enemies: dict[int, EnemyObservation] = {}

    def update(self, state: GameState, events: tuple[GameEvent, ...] = ()) -> None:
        """Intègre ce qui est visible depuis la position actuelle du personnage."""
        if state.config.three_doors and not self._visible:
            self._read_plan(state)
        for event in events:
            if event.type is EventType.DOOR_SEALED:  # on entend les autres portes se fermer
                row, col = event.position
                sealed = known_entity(state.entities.get(event.position))
                self._tiles[row][col] = replace(self._tiles[row][col], entity=sealed)
        for row, col in self._visible:
            tile = self._tiles[row][col]
            self._tiles[row][col] = replace(tile, visibility=Visibility.REMEMBERED)

        origin, turn = state.player.position, state.turn
        self._visible = cells_in_sight(state, origin, state.config.vision_radius)
        for position in self._visible:
            row, col = position
            old = self._tiles[row][col]
            self._tiles[row][col] = TileObservation(
                terrain=state.maze.terrain[row][col],
                visibility=Visibility.VISIBLE,
                entity=known_entity(state.entities.get(position)),
                visited=old.visited or position == origin,
                inspected=old.inspected,
                last_seen_turn=turn,
            )

        if any(event.type is EventType.INSPECTED for event in events):
            for row, col in cells_in_sight(state, origin, state.config.inspect_radius):
                self._tiles[row][col] = replace(self._tiles[row][col], inspected=True)

        self._update_enemies(state)

    def _read_plan(self, state: GameState) -> None:
        """Mode « Trois portes » : le plan montre tout, sauf les pièges et obstacles cachés."""
        for r, row in enumerate(state.maze.terrain):
            for c, terrain in enumerate(row):
                entity = known_entity(state.entities.get(Position(r, c)))
                self._tiles[r][c] = TileObservation(
                    terrain, Visibility.REMEMBERED, entity, last_seen_turn=state.turn
                )

    def _update_enemies(self, state: GameState) -> None:
        visible = set(self._visible)
        remembered = {}
        for enemy_id, seen in self._enemies.items():
            # Case revue sans l'ennemi : sa position n'est plus connue, on l'oublie.
            if seen.enemy.position not in visible:
                remembered[enemy_id] = replace(seen, visible=False)
        for enemy in state.enemies:
            if enemy.position in visible:
                remembered[enemy.enemy_id] = EnemyObservation(enemy, state.turn, True)
        self._enemies = remembered

    def observe(self, state: GameState, events: tuple[GameEvent, ...] = ()) -> Observation:
        """Construit l'observation publique correspondant à la mémoire actuelle."""
        player = state.player
        return Observation(
            position=player.position,
            energy=player.energy,
            max_energy=player.max_energy,
            keys=player.keys,
            turn=player.turns,
            moves=player.moves,
            traps_triggered=player.traps_triggered,
            status=player.status,
            defeat_cause=player.defeat_cause,
            tiles=tuple(tuple(row) for row in self._tiles),
            enemies=tuple(self._enemies[key] for key in sorted(self._enemies)),
            events=events,
            available_actions=self._available_actions(state),
            rules=state.config,
        )

    def _available_actions(self, state: GameState) -> tuple[Action, ...]:
        """Calculé uniquement depuis la mémoire : aucune fuite n'est possible."""
        if state.is_terminal:
            return ()
        actions = []
        for action, (d_row, d_col) in MOVE_DELTAS.items():
            row = state.player.position.row + d_row
            col = state.player.position.col + d_col
            if not (0 <= row < len(self._tiles) and 0 <= col < len(self._tiles[0])):
                continue
            tile = self._tiles[row][col]
            if tile.terrain is Terrain.WALL or is_known_blocker(tile.entity, state.player.keys):
                continue
            actions.append(action)
        return (*actions, Action.INSPECT, Action.WAIT)
