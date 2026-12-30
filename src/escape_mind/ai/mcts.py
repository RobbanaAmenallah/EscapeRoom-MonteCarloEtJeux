"""Monte Carlo Tree Search dans UN monde hypothétique.

Gestion du hasard : à chaque passage par une action, la transition est retirée au sort avec
le moteur, puis on descend dans le nœud correspondant à l'issue obtenue. La fréquence des
issues suit donc le vrai modèle, et la valeur d'une action est une moyenne sur ses issues.

Les positions d'ennemis lointains créeraient presque une issue nouvelle par passage. Pour une
même issue publique (mêmes événements, même énergie), au plus ``max_similar_outcomes``
positions d'ennemis sont conservées ; au-delà, un des nœuds existants est réutilisé.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from random import Random

from escape_mind.ai.config import MCTSConfig
from escape_mind.ai.mcts_node import ActionEdge, MCTSNode
from escape_mind.ai.rollout import RolloutResult, run_rollout
from escape_mind.ai.world_view import WorldView
from escape_mind.core.actions import Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position
from escape_mind.core.transition import available_actions, simulate_transition


@dataclass(slots=True)
class RootActionResult:
    """Bilan d'une action de la racine dans un monde."""

    visits: int = 0
    total_reward: float = 0.0
    victories: int = 0
    defeats: int = 0
    best_value: float = float("-inf")
    best_path: tuple[Position, ...] = ()
    #: Chaque simulation : (cases parcourues, issue). Sert à l'affichage des futurs imaginés.
    futures: list[tuple[tuple[Position, ...], GameStatus]] = field(default_factory=list)

    @property
    def mean_reward(self) -> float:
        return self.total_reward / self.visits


@dataclass(slots=True)
class SearchResult:
    """Résultat d'une recherche. Une action jamais essayée est absente de ``actions``."""

    actions: dict[Action, RootActionResult] = field(default_factory=dict)
    iterations: int = 0
    nodes: int = 1
    root: MCTSNode | None = None


class MCTS:
    def __init__(self, config: MCTSConfig) -> None:
        self._config = config

    def search(
        self,
        initial_state: GameState,
        root_actions: Sequence[Action],
        rng: Random,
        iterations: int | None = None,
        seen: frozenset[Position] | None = None,
        deadline: float | None = None,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> SearchResult:
        """Construit un arbre neuf depuis ``initial_state``, qui n'est jamais modifié.

        ``root_actions`` vient de l'observation réelle : une action bloquée par un obstacle
        supposé reste essayée. ``seen`` : cases connues de l'agent (par défaut, toutes).
        ``deadline`` : instant ``time.perf_counter()`` à ne pas dépasser.
        """
        config = self._config
        iterations = config.iterations_per_world if iterations is None else iterations
        if seen is None:
            maze = initial_state.maze
            seen = frozenset(Position(r, c) for r in range(maze.rows) for c in range(maze.cols))
        view = WorldView(initial_state, seen)
        root = MCTSNode(initial_state, untried_actions=shuffled(root_actions, rng))
        result = SearchResult(root=root)
        if root.is_terminal:
            return result
        for _ in range(iterations):
            if should_stop() or (deadline is not None and time.perf_counter() >= deadline):
                break
            self._iterate(root, view, rng, result)
        return result

    def _iterate(self, root: MCTSNode, view: WorldView, rng: Random, result: SearchResult) -> None:
        """Une itération : sélection, expansion, simulation, rétropropagation."""
        config = self._config
        node = root
        #: (nœud, action, récompense immédiate) à chaque étape de la descente.
        trail: list[tuple[MCTSNode, ActionEdge, float]] = []
        seen = set(view.seen_at_root)
        positions = [root.state.player.position]

        expanded = False
        while not node.is_terminal and not expanded and len(trail) < config.rollout_depth:
            if node.untried_actions:  # 2. Expansion
                edge = ActionEdge(node.untried_actions.pop())
                node.edges[edge.action] = edge
                expanded = True
            else:  # 1. Sélection
                edge = node.select_edge(config.exploration_constant, config.reward)
            node, reward, is_new = self._follow(node, edge, rng, result)
            trail.append((node.parent, edge, reward))
            expanded = expanded or is_new
            seen |= view.cells_in_sight(node.state)
            if node.state.player.position != positions[-1]:
                positions.append(node.state.player.position)

        # 3. Simulation
        if node.is_terminal:
            rollout = RolloutResult(0.0, node.state.status, [positions[-1]], 0)
        else:
            came_from = positions[-2] if len(positions) > 1 else None
            rollout = run_rollout(node.state, view, seen, config, rng, came_from)
        self._finish(node, trail, rollout, positions, result)

    def _finish(
        self, leaf: MCTSNode, trail: list[tuple[MCTSNode, ActionEdge, float]],
        rollout: RolloutResult, positions: list[Position], result: SearchResult,
    ) -> None:
        """Remonte la valeur obtenue, puis l'enregistre dans le bilan de l'action jouée."""
        value = self._backpropagate(leaf, trail, rollout.value)
        result.iterations += 1
        if trail:
            record_simulation(result, trail[0][1].action, value, rollout, positions)

    def _follow(
        self, node: MCTSNode, edge: ActionEdge, rng: Random, result: SearchResult
    ) -> tuple[MCTSNode, float, bool]:
        """Tire une issue de l'action et renvoie (successeur, récompense, est-il nouveau)."""
        config = self._config
        step = simulate_transition(node.state, edge.action, rng, config.reward)
        group = edge.outcomes.setdefault((step.events, step.state.player.energy), {})
        child = group.get(step.state.enemies)
        if child is not None:
            return child, step.reward, False
        full = len(group) >= config.max_similar_outcomes
        if group and (full or result.nodes >= config.max_nodes_per_world):
            return rng.choice(list(group.values())), step.reward, False
        child = MCTSNode(
            step.state, node, edge.action, shuffled(available_actions(step.state), rng)
        )
        if result.nodes >= config.max_nodes_per_world:
            return child, step.reward, True  # simulé, mais pas conservé en mémoire
        group[step.state.enemies] = child
        result.nodes += 1
        return child, step.reward, True

    def _backpropagate(
        self, leaf: MCTSNode, trail: list[tuple[MCTSNode, ActionEdge, float]], value: float
    ) -> float:
        """4. Rétropropagation, de la feuille à la racine : G = r + gamma * G.

        Chaque nœud cumule le retour FUTUR obtenu depuis lui. Il n'y a pas d'adversaire : le
        signe n'est jamais inversé.
        """
        leaf.visits += 1
        leaf.total_reward += value
        for node, edge, reward in reversed(trail):
            value = reward + self._config.discount_factor * value
            edge.visits += 1
            edge.total_reward += value
            node.visits += 1
            node.total_reward += value
        return value


def shuffled(actions: Sequence[Action], rng: Random) -> list[Action]:
    order = list(actions)
    rng.shuffle(order)
    return order


def record_simulation(
    result: SearchResult, action: Action, value: float, rollout: RolloutResult,
    positions: Sequence[Position],
) -> None:
    """``positions`` : cases parcourues dans l'arbre, avant la simulation rapide."""
    path, status = (*positions, *rollout.path[1:]), rollout.status
    stats = result.actions.setdefault(action, RootActionResult())
    stats.futures.append((path, status))
    stats.visits += 1
    stats.total_reward += value
    stats.victories += status is GameStatus.VICTORY
    stats.defeats += status is GameStatus.DEFEAT
    if value > stats.best_value:
        stats.best_value, stats.best_path = value, path
