"""Agent heuristique : explore, ramasse les clés, ouvre les portes, évite le danger connu.

Il n'utilise ni simulation, ni déterminisation, ni MCTS. Sa politique d'exploration est la
même que celle des rollouts : comparer les deux agents mesure donc l'apport de la recherche.
"""

from random import Random

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.ai.explorer import chosen_exit, plan_path, step_along
from escape_mind.ai.world_view import seen_cells
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.enums import Terrain
from escape_mind.core.observation import Observation
from escape_mind.core.position import Position


class HeuristicAgent(BaseAgent):
    def __init__(self, seed: int | None = None) -> None:
        self._rng = Random(seed)

    def choose_action(self, observation: Observation) -> Action:
        return heuristic_action(observation, self._rng)


def heuristic_action(
    observation: Observation, rng: Random, avoid: Position | None = None
) -> Action:
    """Décision immédiate, également utilisée par l'agent MCTS comme référence.

    ``avoid`` : case que l'on vient de quitter volontairement (pas de demi-tour immédiat).
    """
    seen = seen_cells(observation)
    walkable = {p for p in seen if observation.tile_at(p).terrain is not Terrain.WALL}
    entities = {p: e for p in seen if (e := observation.tile_at(p).entity) is not None}
    exits = observation.find_terrain(Terrain.EXIT)
    exit_ = chosen_exit(
        observation.rules, entities, observation.keys, exits[0] if exits else None
    )
    start: Position = observation.find_terrain(Terrain.START)[0]
    path = plan_path(
        observation.position, observation.keys, observation.max_energy - observation.energy,
        seen, walkable, entities, exit_, start,
        (observation.rows, observation.cols), avoid=avoid,
    )
    if path:
        action = step_along(observation.position, path, entities, observation.turn)
        if action in observation.available_actions:
            return action
    moves = [action for action in observation.available_actions if action in MOVE_DELTAS]
    return rng.choice(moves or observation.available_actions)
