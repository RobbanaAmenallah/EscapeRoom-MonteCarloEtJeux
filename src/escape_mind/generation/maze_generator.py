"""Génération procédurale de labyrinthes toujours terminables.

Étapes d'une tentative :
1. creuser un labyrinthe parfait (Recursive Backtracking, version itérative) ;
2. choisir un départ dans un coin et une sortie parmi les salles les plus éloignées ;
3. poser les portes sur l'unique chemin départ-sortie : elles découpent le labyrinthe
   en régions successives, et chaque clé est placée AVANT sa porte ;
4. percer des passages supplémentaires à l'intérieur de chaque région, ce qui crée
   plusieurs itinéraires sans jamais contourner une porte ;
5. placer obstacles, pièges, zones, bonus et ennemis ;
6. faire vérifier le tout par ``maze_validator``.

Les « salles » sont les cases de coordonnées impaires ; les « passages » les relient.
"""

from collections import deque
from collections.abc import Collection, Iterable
from random import Random

from escape_mind.config import KEY_IDS, GameConfig
from escape_mind.core.enums import TrapKind
from escape_mind.core.errors import MazeGenerationError
from escape_mind.core.game_state import GameState
from escape_mind.core.maze import Maze
from escape_mind.core.position import DIRECTIONS, Position, neighbours
from escape_mind.entities import (
    Door,
    Enemy,
    EnergyBonus,
    Entity,
    HazardZone,
    HiddenObstacle,
    Key,
    Trap,
)
from escape_mind.generation.maze_validator import validate_state
from escape_mind.generation.three_doors import build_three_doors

#: La sortie est tirée parmi cette part des salles les plus éloignées du départ.
FAR_EXIT_RATIO = 0.2
#: Probabilité de cacher une clé dans un cul-de-sac plutôt que n'importe où.
DEAD_END_KEY_CHANCE = 0.7
#: Distance minimale entre le départ et un ennemi au début de la partie.
MIN_ENEMY_DISTANCE = 6


class _FailedAttempt(Exception):
    """Tentative abandonnée faute de place : le générateur recommence."""


def generate_state(config: GameConfig, seed: int) -> GameState:
    """Produit l'état initial d'une partie. Même configuration et même graine : même monde."""
    for attempt in range(config.max_generation_attempts):
        rng = Random(f"escape-mind:maze:{seed}:{attempt}")
        try:
            state = _build_candidate(config, rng)
        except _FailedAttempt:
            continue
        if validate_state(state).is_valid:
            return state
    raise MazeGenerationError(
        f"Aucun labyrinthe valide après {config.max_generation_attempts} tentatives "
        f"(configuration « {config.name} », graine {seed}). Réduisez le nombre "
        "d'éléments ou augmentez l'énergie initiale."
    )


def _build_candidate(config: GameConfig, rng: Random) -> GameState:
    if config.three_doors:
        return build_three_doors(config, rng)
    floor = carve_perfect_maze(config.rows, config.cols, rng)
    start, exit_ = _choose_start_and_exit(config, floor, rng)
    entities: dict[Position, Entity] = {}
    doors = _place_doors(config, floor, start, exit_, entities, rng)
    _add_extra_passages(config, floor, doors, rng)
    _place_keys(floor, start, exit_, doors, entities, rng)

    maze = Maze.from_floor(config.rows, config.cols, floor, start, exit_)
    _place_hidden_obstacles(config, floor, start, exit_, entities, rng)
    _place_scattered_entities(config, floor, start, exit_, entities, rng)
    enemies = _place_enemies(config, floor, start, exit_, entities, rng)
    return GameState.initial(maze, config, entities, enemies)


# --- Structure du labyrinthe -------------------------------------------------


def carve_perfect_maze(rows: int, cols: int, rng: Random) -> set[Position]:
    """Recursive Backtracking : une pile explicite évite la limite de récursion."""
    origin = Position(rng.randrange(1, rows, 2), rng.randrange(1, cols, 2))
    floor = {origin}
    stack = [origin]
    while stack:
        room = stack[-1]
        options = [
            (dr, dc)
            for dr, dc in DIRECTIONS
            if 0 < room.row + 2 * dr < rows and 0 < room.col + 2 * dc < cols
            and room.shifted(2 * dr, 2 * dc) not in floor
        ]
        if not options:
            stack.pop()
            continue
        dr, dc = rng.choice(options)
        floor.add(room.shifted(dr, dc))
        stack.append(room.shifted(2 * dr, 2 * dc))
        floor.add(stack[-1])
    return floor


def _choose_start_and_exit(
    config: GameConfig, floor: set[Position], rng: Random
) -> tuple[Position, Position]:
    corners = [
        Position(row, col) for row in (1, config.rows - 2) for col in (1, config.cols - 2)
    ]
    start = rng.choice(corners)
    distances = _distances(floor, start)
    rooms = sorted((p for p in floor if _is_room(p) and p != start), key=lambda p: (-distances[p], p))
    return start, rng.choice(rooms[: max(1, int(len(rooms) * FAR_EXIT_RATIO))])


def _place_doors(
    config: GameConfig,
    floor: set[Position],
    start: Position,
    exit_: Position,
    entities: dict[Position, Entity],
    rng: Random,
) -> list[Position]:
    """Répartit les portes sur le chemin principal, dans l'ordre où on les rencontre."""
    if config.num_doors == 0:
        return []
    passages = [p for p in _shortest_path(floor, start, exit_) if not _is_room(p)]
    segment = len(passages) / (config.num_doors + 1)
    if segment < 2:
        raise _FailedAttempt
    key_ids = rng.sample(KEY_IDS, config.num_doors)
    doors = []
    for index, key_id in enumerate(key_ids):
        # Porte n : autour de la fraction n / (nombre de portes + 1) du chemin.
        low, high = int((index + 0.6) * segment), int((index + 1.4) * segment)
        candidates = [p for p in passages[max(1, low) : high + 1] if p not in entities]
        if not candidates:
            raise _FailedAttempt
        position = rng.choice(candidates)
        entities[position] = Door(key_id)
        doors.append(position)
    return doors


def _add_extra_passages(
    config: GameConfig, floor: set[Position], doors: list[Position], rng: Random
) -> None:
    """Relie des salles voisines d'une même région pour créer des itinéraires alternatifs."""
    region: dict[Position, int] = {}
    for room in sorted(p for p in floor if _is_room(p)):
        if room not in region:
            region.update(dict.fromkeys(_distances(floor, room, doors), len(region)))

    candidates = []
    for row in range(1, config.rows - 1):
        for col in range(1, config.cols - 1):
            wall = Position(row, col)
            if wall in floor or row % 2 == col % 2:
                continue
            step = (1, 0) if row % 2 == 0 else (0, 1)
            side_a, side_b = wall.shifted(-step[0], -step[1]), wall.shifted(*step)
            if region[side_a] == region[side_b]:
                candidates.append(wall)
    rng.shuffle(candidates)
    floor.update(candidates[: config.extra_passages])


# --- Placement des éléments --------------------------------------------------


def _place_keys(
    floor: set[Position],
    start: Position,
    exit_: Position,
    doors: list[Position],
    entities: dict[Position, Entity],
    rng: Random,
) -> None:
    """Place chaque clé dans la région qui précède immédiatement sa porte.

    La clé est donc toujours accessible avant la porte, sans imposer de retour en
    arrière à travers tout le labyrinthe.
    """
    previous: set[Position] = set()
    for index, door in enumerate(doors):
        accessible = set(_distances(floor, start, doors[index:]))
        reachable, previous = accessible - previous, accessible
        free = sorted(p for p in reachable if p not in entities and p not in (start, exit_))
        dead_ends = [p for p in free if _degree(floor, p) == 1]
        use_dead_end = dead_ends and rng.random() < DEAD_END_KEY_CHANCE
        if not free:
            raise _FailedAttempt
        entities[rng.choice(dead_ends if use_dead_end else free)] = Key(entities[door].key_id)


def _place_hidden_obstacles(
    config: GameConfig,
    floor: set[Position],
    start: Position,
    exit_: Position,
    entities: dict[Position, Entity],
    rng: Random,
) -> None:
    """Bloque des passages sans jamais isoler une clé, une porte ou la sortie."""
    essential = {exit_} | {p for p, e in entities.items() if isinstance(e, (Key, Door))}
    candidates = sorted(p for p in floor if not _is_room(p) and p not in entities)
    rng.shuffle(candidates)
    blocked: list[Position] = []
    for position in candidates:
        if len(blocked) == config.num_hidden_obstacles:
            break
        if position in neighbours(start):
            continue
        # Les régions ne communiquent que par les portes : la connexité globale suffit.
        if essential <= _distances(floor, start, [*blocked, position]).keys():
            blocked.append(position)
            entities[position] = HiddenObstacle()
    if len(blocked) < config.num_hidden_obstacles:
        raise _FailedAttempt


def _place_scattered_entities(
    config: GameConfig,
    floor: set[Position],
    start: Position,
    exit_: Position,
    entities: dict[Position, Entity],
    rng: Random,
) -> None:
    """Pièges et zones n'importe où hors du départ ; bonus de préférence en cul-de-sac."""
    free = sorted(p for p in floor if p not in entities and p not in (start, exit_))
    rng.shuffle(free)

    free.sort(key=lambda p: _degree(floor, p) == 1)  # tri stable : culs-de-sac à la fin
    for _ in range(config.num_energy_bonuses):
        if not free:
            raise _FailedAttempt
        entities[free.pop()] = EnergyBonus(config.bonus_energy)

    dangers: list[Entity] = []
    dangers += [Trap(TrapKind.ENERGY, config.energy_trap_damage)] * config.num_energy_traps
    dangers += [
        Trap(
            TrapKind.PROBABILISTIC,
            config.probabilistic_trap_damage,
            probability=config.probabilistic_trap_chance,
        )
    ] * config.num_probabilistic_traps
    dangers += [
        Trap(TrapKind.SINGLE_USE, config.single_use_trap_damage, single_use=True)
    ] * config.num_single_use_traps
    dangers += [
        HazardZone(
            config.hazard_damage,
            config.hazard_period,
            config.hazard_active_turns,
            rng.randrange(config.hazard_period),
        )
        for _ in range(config.num_hazard_zones)
    ]
    cells = [p for p in free if p not in neighbours(start)]
    if len(cells) < len(dangers):
        raise _FailedAttempt
    entities.update(zip(rng.sample(cells, len(dangers)), dangers))


def _place_enemies(
    config: GameConfig,
    floor: set[Position],
    start: Position,
    exit_: Position,
    entities: dict[Position, Entity],
    rng: Random,
) -> tuple[Enemy, ...]:
    cells = sorted(
        p for p in floor
        if p not in entities and p != exit_ and p.manhattan(start) >= MIN_ENEMY_DISTANCE
    )
    if len(cells) < config.num_enemies:
        raise _FailedAttempt
    return tuple(
        Enemy(index, position)
        for index, position in enumerate(rng.sample(cells, config.num_enemies))
    )


# --- Outils de graphe --------------------------------------------------------


def _is_room(position: Position) -> bool:
    return position.row % 2 == 1 and position.col % 2 == 1


def _degree(floor: set[Position], position: Position) -> int:
    return sum(cell in floor for cell in neighbours(position))


def _distances(
    floor: set[Position], origin: Position, blocked: Iterable[Position] = ()
) -> dict[Position, int]:
    """Parcours en largeur : distance de chaque case accessible sans passer par ``blocked``."""
    forbidden = frozenset(blocked)
    distances = {origin: 0}
    queue = deque([origin])
    while queue:
        current = queue.popleft()
        for cell in neighbours(current):
            if cell in floor and cell not in forbidden and cell not in distances:
                distances[cell] = distances[current] + 1
                queue.append(cell)
    return distances


def _shortest_path(
    floor: Collection[Position], start: Position, goal: Position
) -> list[Position]:
    distances = _distances(set(floor), goal)
    path = [start]
    while path[-1] != goal:
        path.append(min(neighbours(path[-1]), key=lambda p: distances.get(p, len(floor))))
    return path
