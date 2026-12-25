"""Vérifie qu'un labyrinthe est cohérent et réellement terminable."""

import heapq
from dataclasses import dataclass

from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position, neighbours
from escape_mind.entities import Door, HazardZone, HiddenObstacle, Key, Trap


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """``minimal_cost`` et ``path`` décrivent le trajet garanti le moins coûteux."""

    errors: tuple[str, ...]
    minimal_cost: int | None = None
    path: tuple[Position, ...] = ()

    @property
    def is_valid(self) -> bool:
        return not self.errors


def validate_state(state: GameState) -> ValidationReport:
    """Contrôle le placement des éléments puis l'existence d'un trajet abordable."""
    config, maze = state.config, state.maze
    errors = []
    for position in state.entities:
        if position not in maze.walkable:
            errors.append(f"Entité dans un mur : {position}.")
        elif position in (maze.start, maze.exit):
            errors.append(f"Entité sur le départ ou la sortie : {position}.")
    for enemy in state.enemies:
        if enemy.position not in maze.walkable or enemy.position == maze.start:
            errors.append(f"Ennemi mal placé : {enemy.position}.")

    solution = find_cheapest_path(state)
    if solution is None:
        errors.append("La sortie est inaccessible.")
        return ValidationReport(tuple(errors))

    cost, path = solution
    if cost > config.initial_energy * config.max_path_cost_ratio or cost >= config.initial_energy:
        errors.append(f"Le trajet minimal est trop coûteux ({cost} points d'énergie).")
    if len(path) - 1 > config.max_turns:
        errors.append("Le trajet minimal dépasse la limite de tours.")
    return ValidationReport(tuple(errors), cost, path)


def find_cheapest_path(state: GameState) -> tuple[int, tuple[Position, ...]] | None:
    """Algorithme de Dijkstra sur les nœuds (case, clés ramassées, portes ouvertes).

    Le coût est volontairement pessimiste : chaque piège se déclenche à chaque passage,
    chaque zone dangereuse est active et les bonus sont ignorés. Le trajet trouvé reste
    donc réalisable quel que soit le hasard des pièges. Les ennemis, mobiles, ne sont
    pas pris en compte.
    """
    maze, config = state.maze, state.config
    key_bits: dict[Position, int] = {}
    door_bits: dict[Position, int] = {}
    key_ids: dict[Position, str] = {}
    for position, entity in state.entities.items():
        if isinstance(entity, Key):
            key_bits[position] = 1 << len(key_bits)
            key_ids[position] = entity.key_id
        elif isinstance(entity, Door) and not entity.is_open:
            door_bits[position] = 1 << len(door_bits)

    def has_key_for(door: Door, collected: int, opened: int) -> bool:
        owned = state.player.keys.count(door.key_id) + sum(
            1 for cell, bit in key_bits.items() if collected & bit and key_ids[cell] == door.key_id
        )
        used = sum(
            1 for cell, bit in door_bits.items()
            if opened & bit and state.entities[cell].key_id == door.key_id
        )
        return owned > used

    Node = tuple[Position, int, int]
    source: Node = (state.player.position, 0, 0)
    best: dict[Node, int] = {source: 0}
    parents: dict[Node, Node] = {}
    queue: list[tuple[int, Node]] = [(0, source)]

    while queue:
        cost, node = heapq.heappop(queue)
        if cost > best[node]:
            continue
        position, collected, opened = node
        if position == maze.exit:
            path = [position]
            while node in parents:
                node = parents[node]
                path.append(node[0])
            return cost, tuple(reversed(path))

        for target in neighbours(position):
            if target not in maze.walkable:
                continue
            entity = state.entities.get(target)
            new_collected, new_opened = collected, opened
            step_cost = config.move_cost
            if isinstance(entity, HiddenObstacle):
                continue
            if target in door_bits and not opened & door_bits[target]:
                if not has_key_for(entity, collected, opened):
                    continue
                new_opened |= door_bits[target]
            elif isinstance(entity, Key):
                new_collected |= key_bits[target]
            elif isinstance(entity, Trap) and entity.active:
                step_cost += entity.damage
            elif isinstance(entity, HazardZone) and entity.active_turns > 0:
                step_cost += entity.damage

            successor = (target, new_collected, new_opened)
            new_cost = cost + step_cost
            if new_cost < best.get(successor, new_cost + 1):
                best[successor] = new_cost
                parents[successor] = node
                heapq.heappush(queue, (new_cost, successor))
    return None
