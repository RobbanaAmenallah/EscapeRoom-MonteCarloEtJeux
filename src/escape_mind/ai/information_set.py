"""Information Set MCTS : UN SEUL arbre partagé par tous les mondes.

PIMC construit un arbre par monde. Dans chacun, l'arbre finit par « savoir » où sont les pièges
supposés et joue différemment selon le monde, ce que le vrai joueur ne peut pas faire (*strategy
fusion*). Ici, un nœud ne représente pas un état mais un ENSEMBLE D'INFORMATION : tout ce que le
personnage a pu percevoir depuis la décision réelle. Deux mondes qui donnent les mêmes
observations partagent donc le même nœud, et doivent y jouer la même action.

Variante « single observer » (Cowling, Powley et Whitehouse, 2012), avec deux particularités :

- les mondes sont parcourus à tour de rôle au lieu d'être tirés au sort ;
- à la racine, chaque action est d'abord essayée une fois DANS CHAQUE MONDE. Les actions sont ainsi
  comparées sur les mêmes mondes, ce qu'exige le test d'écart de l'agent.

Les actions possibles se déduisent toujours de ce que le personnage voit : elles sont les mêmes
dans tous les mondes d'un nœud. Le compteur de disponibilité de l'article est donc inutile ici.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from math import log, sqrt
from random import Random

from escape_mind.ai.config import MCTSConfig
from escape_mind.ai.mcts import SearchResult, record_simulation, shuffled
from escape_mind.ai.rollout import RolloutResult, run_rollout
from escape_mind.ai.world_view import WorldView
from escape_mind.core.actions import Action
from escape_mind.core.game_state import GameState
from escape_mind.core.observation import known_entity
from escape_mind.core.position import Position
from escape_mind.core.transition import available_actions, simulate_transition


@dataclass(slots=True, eq=False)
class InformationSetEdge:
    action: Action
    visits: int = 0
    total_reward: float = 0.0
    #: Ce que le personnage perçoit après l'action -> nœud suivant.
    children: dict[tuple, "InformationSetNode"] = field(default_factory=dict)


@dataclass(slots=True, eq=False)
class InformationSetNode:
    """Ne contient aucun état : l'état dépend du monde en cours de simulation."""

    untried_actions: list[Action]
    edges: dict[Action, InformationSetEdge] = field(default_factory=dict)
    visits: int = 0


def perceive(state: GameState, view: WorldView, events: tuple) -> tuple:
    """Signature de tout ce que le personnage perçoit après un tour, et rien de plus."""
    maze, entities, sight = state.maze, state.entities, view.cells_in_sight(state)
    surroundings = frozenset(
        (cell, cell in maze.walkable, cell == maze.exit, known_entity(entities.get(cell)))
        for cell in sight
    )
    enemies = tuple(enemy for enemy in state.enemies if enemy.position in sight)
    return events, state.player.energy, surroundings, enemies


class InformationSetMCTS:
    def __init__(self, config: MCTSConfig) -> None:
        self._config = config
        #: Arbre de la dernière recherche et son nombre de nœuds, pour les tests et l'analyse.
        self.root: InformationSetNode | None = None
        self.nodes = 0

    def search(
        self,
        worlds: Sequence[GameState],
        root_actions: Sequence[Action],
        rng: Random,
        seen: frozenset[Position],
        deadline: float | None = None,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> list[SearchResult]:
        """Un bilan par monde, comme pour des arbres séparés, mais issu d'un arbre commun."""
        self.root, self.nodes = InformationSetNode(list(root_actions)), 1
        results = [SearchResult() for _ in worlds]
        views = [WorldView(world, seen) for world in worlds]
        waiting = [shuffled(root_actions, rng) for _ in worlds]
        for _ in range(self._config.iterations_per_world):
            for world, view, untried, result in zip(worlds, views, waiting, results):
                if should_stop() or (deadline is not None and time.perf_counter() >= deadline):
                    return results
                if not world.is_terminal:
                    self._iterate(world, view, untried, rng, result)
        return results

    def _iterate(
        self, world: GameState, view: WorldView, untried_here: list[Action], rng: Random,
        result: SearchResult,
    ) -> None:
        config = self._config
        node, state = self.root, world
        trail: list[tuple[InformationSetNode, InformationSetEdge, float]] = []
        seen = set(view.seen_at_root)
        positions = [state.player.position]

        expanded = False
        while not state.is_terminal and not expanded and len(trail) < config.rollout_depth:
            if node is self.root and untried_here:
                edge = self._edge(node, untried_here.pop())
            elif node is not self.root and node.untried_actions:  # 2. Expansion
                edge = self._edge(node, node.untried_actions.pop())
                expanded = True
            else:  # 1. Sélection
                edge = self._select(node)
            step = simulate_transition(state, edge.action, rng, config.reward)
            trail.append((node, edge, step.reward))
            state = step.state
            node, is_new = self._child(edge, perceive(state, view, step.events), state, rng)
            expanded = expanded or is_new
            seen |= view.cells_in_sight(state)
            if state.player.position != positions[-1]:
                positions.append(state.player.position)

        # 3. Simulation
        if state.is_terminal:
            rollout = RolloutResult(0.0, state.status, [positions[-1]], 0)
        else:
            came_from = positions[-2] if len(positions) > 1 else None
            rollout = run_rollout(state, view, seen, config, rng, came_from)

        # 4. Rétropropagation : les statistiques sont communes à tous les mondes
        value = rollout.value
        node.visits += 1
        for parent, edge, reward in reversed(trail):
            value = reward + config.discount_factor * value
            edge.visits += 1
            edge.total_reward += value
            parent.visits += 1
        result.iterations += 1
        record_simulation(result, trail[0][1].action, value, rollout, positions)

    @staticmethod
    def _edge(node: InformationSetNode, action: Action) -> InformationSetEdge:
        return node.edges.setdefault(action, InformationSetEdge(action))

    def _child(
        self, edge: InformationSetEdge, percept: tuple, state: GameState, rng: Random
    ) -> tuple[InformationSetNode, bool]:
        child = edge.children.get(percept)
        if child is not None:
            return child, False
        child = InformationSetNode(shuffled(available_actions(state), rng))
        if self.nodes < self._config.max_nodes_per_world:
            edge.children[percept] = child
            self.nodes += 1
        return child, True

    def _select(self, node: InformationSetNode) -> InformationSetEdge:
        """UCT, avec des moyennes calculées sur TOUS les mondes passés par ce nœud."""
        config, log_visits = self._config, log(max(1, node.visits))

        def score(edge: InformationSetEdge) -> float:
            if edge.visits == 0:
                return float("inf")
            mean = config.reward.normalize(edge.total_reward / edge.visits)
            return mean + config.exploration_constant * sqrt(log_visits / edge.visits)

        return max(node.edges.values(), key=score)
