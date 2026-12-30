"""Politique d'exploration simple, partagée par l'agent heuristique et les rollouts.

Elle ne raisonne que sur des cases VUES. Dans un rollout, « vu » signifie vu par le
personnage simulé : l'élément caché d'un monde hypothétique n'influence donc pas ses choix
avant d'être découvert.

Structure publique utilisée : les cases (pair, pair) et le bord sont toujours des murs.
"""

from collections.abc import Collection, Mapping, Set
from functools import lru_cache
from random import Random

from escape_mind.config import GameConfig
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.position import Position, neighbours
from escape_mind.entities import Door, EnergyBonus, Entity, HazardZone, HiddenObstacle, Key, Trap

#: Détour accepté, en cases, pour préférer un objectif utile à une simple zone inconnue.
KEY_BIAS = 8.0
DOOR_BIAS = 8.0
BONUS_BIAS = 10.0
#: La sortie est loin du départ : à distance égale, explorer plutôt en s'en éloignant.
AWAY_BIAS = 0.25

_ACTION_OF_DELTA = {delta: action for action, delta in MOVE_DELTAS.items()}


@lru_cache(maxsize=32)
def corridor_map(rows: int, cols: int) -> dict[Position, tuple[Position, ...]]:
    """Pour chaque case, ses voisins qui peuvent être praticables d'après la structure publique."""
    inside = {
        Position(r, c) for r in range(1, rows - 1) for c in range(1, cols - 1) if r % 2 or c % 2
    }
    return {
        cell: tuple(other for other in neighbours(cell) if other in inside)
        for cell in (Position(r, c) for r in range(rows) for c in range(cols))
    }


def action_towards(origin: Position, target: Position) -> Action:
    return _ACTION_OF_DELTA[target.row - origin.row, target.col - origin.col]


def chosen_exit(
    config: GameConfig, entities: Mapping[Position, Entity], keys: Collection[str],
    exit_: Position | None,
) -> Position | None:
    """Mode « Trois portes » : qui est allé chercher la clé se dirige vers sa porte.

    Renvoie ``None`` pour que ``plan_path`` vise cette porte au lieu du plus court chemin vers la
    sortie. Dans les autres niveaux, la sortie est renvoyée telle quelle.
    """
    if config.three_doors and any(
        type(e) is Door and not e.is_open and e.can_open(keys) for e in entities.values()
    ):
        return None
    return exit_


def plan_path(
    position: Position,
    keys: Collection[str],
    missing_energy: int,
    seen: Set[Position],
    open_cells: Set[Position],
    entities: Mapping[Position, Entity],
    exit_: Position | None,
    start: Position,
    size: tuple[int, int],
    rng: Random | None = None,
    noise: float = 0.0,
    avoid: Position | None = None,
) -> list[Position]:
    """Chemin vers le meilleur objectif connu, à l'envers : ``path[-1]`` est la case suivante.

    Sortie si elle est vue et accessible, sinon le plus intéressant parmi clé, porte
    ouvrable, bonus utile et frontière de l'inconnu. Les pièges révélés sont contournés, sauf
    s'il n'existe aucun autre passage. ``open_cells`` : cases vues et praticables. Liste vide si rien n'est accessible.

    ``avoid`` : case que l'on vient de quitter. Le demi-tour n'est alors choisi que si aucune
    autre direction ne mène à un objectif.
    """
    attempts = [(True, avoid)] if avoid is not None else []
    for avoid_traps, closed in (*attempts, (True, None), (False, None)):
        path = _search(
            position, keys, missing_energy, seen, open_cells, entities, exit_, start, size,
            rng, noise, avoid_traps, closed,
        )
        if path:
            return path
    return []


def _search(
    position, keys, missing_energy, seen, open_cells, entities, exit_, start, size, rng, noise,
    avoid_traps, closed,
) -> list[Position]:
    """Parcours en largeur des cases vues, arrêté dès qu'aucune case plus lointaine ne peut gagner."""
    corridors = corridor_map(*size)
    exit_seen = exit_ is not None and exit_ in seen
    biases = _biases(position, keys, missing_energy, seen, entities)
    largest_bias = max(biases.values(), default=0.0) + AWAY_BIAS * position.manhattan(start)
    came_from: dict[Position, Position | None] = {position: None}
    level, distance = [position], 0
    best, best_score = None, float("inf")
    while level:
        following = []
        for cell in level:
            if exit_seen and cell == exit_:
                return _trace(came_from, cell)
            bias = biases.get(cell)
            entity = entities.get(cell) if cell in entities else None
            closed_door = type(entity) is Door and not entity.is_open
            for target in corridors[cell]:
                if target in open_cells:
                    if closed_door or target in came_from or target == closed:
                        continue
                    if target in entities and _blocks(entities[target], keys, avoid_traps):
                        continue
                    came_from[target] = cell
                    following.append(target)
                elif bias is None and target not in seen and cell != position:
                    bias = 0.0  # frontière : une case voisine reste inconnue
            if bias is not None:
                score = distance - bias - AWAY_BIAS * cell.manhattan(start)
                if noise:
                    score += noise * rng.random()
                if score < best_score:
                    best, best_score = cell, score
        level, distance = following, distance + 1
        if not exit_seen and (1 - AWAY_BIAS) * distance - largest_bias > best_score:
            break
    return _trace(came_from, best) if best is not None else []


def _biases(position, keys, missing_energy, seen, entities) -> dict[Position, float]:
    """Éléments vus qui méritent un détour."""
    biases = {}
    for cell, entity in entities.items():
        kind = type(entity)
        if cell not in seen or cell == position:
            continue
        if kind is Key:
            biases[cell] = KEY_BIAS
        elif kind is Door and not entity.is_open and entity.can_open(keys):
            biases[cell] = DOOR_BIAS
        elif kind is EnergyBonus and 4 * missing_energy >= 3 * entity.amount:
            biases[cell] = BONUS_BIAS
    return biases


def _blocks(entity: Entity, keys: Collection[str], avoid_traps: bool) -> bool:
    """Un élément non révélé ne bloque pas : le personnage ignore sa présence."""
    kind = type(entity)
    if kind is HiddenObstacle:
        return entity.revealed
    if kind is Door:
        return not entity.is_open and not entity.can_open(keys)
    return kind is Trap and avoid_traps and entity.revealed and entity.active


def is_frontier(cell: Position, seen: Set[Position], size: tuple[int, int]) -> bool:
    return any(target not in seen for target in corridor_map(*size)[cell])


def _trace(came_from, cell: Position) -> list[Position]:
    path = []
    while came_from[cell] is not None:
        path.append(cell)
        cell = came_from[cell]
    return path


def step_along(
    position: Position, path: list[Position], entities: Mapping[Position, Entity], turn: int
) -> Action:
    """Prochaine action pour suivre ``path``, en laissant s'éteindre une zone dangereuse."""
    zone = entities.get(path[-1])
    if type(zone) is HazardZone and zone.is_active(turn + 1):
        here = entities.get(position)
        if not (type(here) is HazardZone and here.is_active(turn + 1)):
            return Action.WAIT
    return action_towards(position, path[-1])
