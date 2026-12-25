"""Passerelle entre une observation et un monde hypothétique.

Ces fonctions ne génèrent AUCUNE déterminisation : elles assemblent et vérifient un
monde complet proposé par le module d'IA (partie 2).
"""

from escape_mind.core.enums import Terrain
from escape_mind.core.game_state import GameState
from escape_mind.core.maze import Maze
from escape_mind.core.observation import Observation, known_entity
from escape_mind.core.player import Player
from escape_mind.core.position import Position
from escape_mind.entities import Enemy, Entity, HiddenObstacle


def build_hypothetical_state(
    observation: Observation,
    maze: Maze,
    entities: dict[Position, Entity],
    enemies: tuple[Enemy, ...] = (),
) -> GameState:
    """Assemble un état complet : le personnage vient de l'observation, le reste de l'IA."""
    player = Player(
        position=observation.position,
        energy=observation.energy,
        max_energy=observation.max_energy,
        keys=observation.keys,
        turns=observation.turn,
        moves=observation.moves,
        traps_triggered=observation.traps_triggered,
        status=observation.status,
        defeat_cause=observation.defeat_cause,
    )
    return GameState(maze, observation.rules, player, dict(entities), tuple(enemies))


def find_inconsistencies(state: GameState, observation: Observation) -> tuple[str, ...]:
    """Contradictions entre un monde hypothétique et l'observation (vide si compatible)."""
    if (state.maze.rows, state.maze.cols) != (observation.rows, observation.cols):
        return ("Les dimensions du labyrinthe diffèrent.",)

    problems = []
    player = state.player
    if (player.position, player.energy, player.keys, player.turns) != (
        observation.position, observation.energy, observation.keys, observation.turn,
    ):
        problems.append("Le personnage ne correspond pas à l'observation.")

    for r, row in enumerate(observation.tiles):
        for c, tile in enumerate(row):
            if tile.terrain is Terrain.UNKNOWN:
                continue
            position = Position(r, c)
            entity = state.entities.get(position)
            if state.maze.terrain[r][c] is not tile.terrain:
                problems.append(f"Terrain différent en {position}.")
            if known_entity(entity) != tile.entity:
                problems.append(f"Entité visible différente en {position}.")
            elif entity != tile.entity and tile.inspected:
                problems.append(f"Élément caché sur la case inspectée {position}.")
            elif entity != tile.entity and tile.visited and isinstance(entity, HiddenObstacle):
                problems.append(f"Obstacle caché sur la case déjà traversée {position}.")

    for seen in observation.enemies:
        if seen.visible and seen.enemy not in state.enemies:
            problems.append(f"L'ennemi visible en {seen.enemy.position} est absent.")
    return tuple(problems)
