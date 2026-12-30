"""Mode « Trois portes » : un raccourci piégé, un détour plus sûr ou un passage à clé.

Le personnage connaît le plan dès le départ : couloirs, portes, clé et sortie. Il ne sait pas où
sont les pièges. Franchir une porte condamne les deux autres : le choix est définitif.

    clé ── départ ─┬─ porte A : raccourci, le plus de pièges
                   ├─ porte B : détour, moins de pièges
                   └─ porte C : aucun piège, mais il faut d'abord aller chercher la clé

Règles publiques : chaque piège est posé dans le raccourci avec la probabilité
``shortcut_risk``, sinon dans le détour, puis dans une case au hasard de ce passage. Les longueurs
et la distance de la clé changent d'une partie à l'autre : aucune porte n'est toujours la meilleure.
"""

from collections.abc import Collection, Iterable
from random import Random

from escape_mind.config import KEY_IDS, GameConfig
from escape_mind.core.enums import TrapKind
from escape_mind.core.game_state import GameState
from escape_mind.core.maze import Maze
from escape_mind.core.position import DIRECTIONS, Position, neighbours
from escape_mind.entities import Door, Entity, Key, Trap

#: Couleur de chaque porte. La clé ouvre la porte C.
SHORTCUT, DETOUR, LOCKED = KEY_IDS[2], KEY_IDS[3], KEY_IDS[0]
DOOR_LETTERS = {SHORTCUT: "A", DETOUR: "B", LOCKED: "C"}
#: Colonne du départ, avant symétrie. La clé se cache à gauche, les passages sont à droite.
START_COLUMN = 5
#: Nombre de salles parcourues dans chaque passage : minimum et maximum.
DETOUR_ROOMS, LOCKED_ROOMS, KEY_ROOMS = (13, 21), (9, 17), (3, 13)


def build_three_doors(config: GameConfig, rng: Random) -> GameState:
    """Une disposition candidate. Le générateur vérifie ensuite qu'elle est faisable."""
    middle, last = config.rows // 2, config.cols - 2
    start, exit_ = Position(middle, START_COLUMN), Position(middle, last)
    right = range(START_COLUMN, config.cols - 1, 2)
    above, below = range(1, middle, 2), range(middle + 2, config.rows - 1, 2)

    detour = _winding_path(
        above, right, Position(middle - 2, START_COLUMN), Position(middle - 2, last), DETOUR_ROOMS, rng
    )
    locked = _winding_path(
        below, right, Position(middle + 2, START_COLUMN), Position(middle + 2, last), LOCKED_ROOMS, rng
    )
    to_key = _winding_path(
        range(1, config.rows - 1, 2), range(1, START_COLUMN, 2), Position(middle, START_COLUMN - 2),
        None, KEY_ROOMS, rng,
    )
    doors = {
        SHORTCUT: start.shifted(0, 1), DETOUR: start.shifted(-1, 0), LOCKED: start.shifted(1, 0),
    }
    floor = {start, exit_, start.shifted(0, -1), exit_.shifted(-1, 0), exit_.shifted(1, 0)}
    floor.update(doors.values(), detour, locked, to_key)
    floor.update(Position(middle, col) for col in range(START_COLUMN, last))
    entities: dict[Position, Entity] = {
        cell: Door(color, is_open=color != LOCKED) for color, cell in doors.items()
    }
    entities[to_key[-1]] = Key(LOCKED)

    # Symétries : la porte A n'est pas toujours du même côté.
    flip_rows, flip_cols = rng.random() < 0.5, rng.random() < 0.5

    def flip(cell: Position) -> Position:
        return Position(
            config.rows - 1 - cell.row if flip_rows else cell.row,
            config.cols - 1 - cell.col if flip_cols else cell.col,
        )

    maze = Maze.from_floor(
        config.rows, config.cols, map(flip, floor), flip(start), flip(exit_)
    )
    entities = {flip(cell): entity for cell, entity in entities.items()}
    _place_traps(config, maze, entities, rng)
    return GameState.initial(maze, config, entities)


def _winding_path(
    rows: Iterable[int], cols: Iterable[int], origin: Position, target: Position | None,
    lengths: tuple[int, int], rng: Random,
) -> list[Position]:
    """Couloir sinueux et sans bifurcation, d'une longueur tirée au sort dans ``lengths``.

    Marche au hasard sans repasser par une salle, recommencée jusqu'à la bonne longueur.
    ``target=None`` : le couloir se termine n'importe où.
    """
    rooms = {Position(r, c) for r in rows for c in cols}
    wanted = [
        n for n in range(lengths[0], lengths[1] + 1)
        if n <= len(rooms) - 1
        and (target is None or n % 2 == (origin.manhattan(target) // 2) % 2)
    ]
    length = rng.choice(wanted)
    while True:
        room, path, visited = origin, [origin], {origin}
        for _ in range(length):
            options = [
                (dr, dc) for dr, dc in DIRECTIONS
                if (other := room.shifted(2 * dr, 2 * dc)) in rooms and other not in visited
            ]
            if not options or room == target:
                break
            dr, dc = rng.choice(options)
            path += [room.shifted(dr, dc), room.shifted(2 * dr, 2 * dc)]
            room = path[-1]
            visited.add(room)
        if len(visited) == length + 1 and target in (None, room):
            return path


def route_cells(
    walkable: Collection[Position], start: Position, exit_: Position, door: Position
) -> set[Position]:
    """Cases du passage derrière ``door``, porte exclue. Se déduit du plan, donc publique."""
    found, stack = {start, exit_, door}, [door]
    while stack:
        for cell in neighbours(stack.pop()):
            if cell in walkable and cell not in found:
                found.add(cell)
                stack.append(cell)
    return found - {start, exit_, door}


def trap_weights(
    config: GameConfig, walkable: Collection[Position], start: Position, exit_: Position,
    entities: dict[Position, Entity],
) -> dict[Position, float]:
    """Probabilité publique qu'un piège donné soit posé dans chaque case."""
    weights = {}
    for color, share in ((SHORTCUT, config.shortcut_risk), (DETOUR, 1.0 - config.shortcut_risk)):
        door = next(p for p, e in entities.items() if isinstance(e, Door) and e.key_id == color)
        cells = route_cells(walkable, start, exit_, door)
        weights.update(dict.fromkeys(cells, share / len(cells)))
    return weights


def all_traps(config: GameConfig) -> list[Trap]:
    return [
        *[Trap(TrapKind.ENERGY, config.energy_trap_damage)] * config.num_energy_traps,
        *[Trap(TrapKind.PROBABILISTIC, config.probabilistic_trap_damage,
               probability=config.probabilistic_trap_chance)] * config.num_probabilistic_traps,
        *[Trap(TrapKind.SINGLE_USE, config.single_use_trap_damage, single_use=True)]
        * config.num_single_use_traps,
    ]


def _place_traps(config: GameConfig, maze: Maze, entities, rng: Random) -> None:
    weights = trap_weights(config, maze.walkable, maze.start, maze.exit, entities)
    for trap in all_traps(config):
        cells = sorted(cell for cell in weights if cell not in entities)
        entities[rng.choices(cells, [weights[cell] for cell in cells])[0]] = trap
