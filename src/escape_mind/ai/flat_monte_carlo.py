"""Monte Carlo « à plat » dans UN monde hypothétique : les simulations de MCTS, sans l'arbre.

Le budget est réparti également entre les actions possibles maintenant, et chaque simulation
continue aussitôt avec la politique rapide. Mondes, simulations, agrégation et test d'écart
sont les mêmes que pour MCTS : comparer les deux mesure donc ce qu'apporte l'arbre.
"""

from collections.abc import Sequence
from random import Random

from escape_mind.ai.mcts import MCTS, SearchResult
from escape_mind.ai.mcts_node import ActionEdge, MCTSNode
from escape_mind.ai.rollout import RolloutResult, run_rollout
from escape_mind.ai.world_view import WorldView


class FlatMonteCarlo(MCTS):
    """Remplace seulement l'itération : boucle, budget et résultats viennent de ``MCTS``."""

    def _iterate(self, root: MCTSNode, view: WorldView, rng: Random, result: SearchResult) -> None:
        edge = self._next_action(root)
        child, reward, _ = self._follow(root, edge, rng, result)
        seen = set(view.seen_at_root) | view.cells_in_sight(child.state)
        positions = [root.state.player.position]
        if child.state.player.position != positions[0]:
            positions.append(child.state.player.position)
        if child.is_terminal:
            rollout = RolloutResult(0.0, child.state.status, [positions[-1]], 0)
        else:
            came_from = positions[0] if len(positions) > 1 else None
            rollout = run_rollout(child.state, view, seen, self._config, rng, came_from)
        self._finish(child, [(root, edge, reward)], rollout, positions, result)

    @staticmethod
    def _next_action(root: MCTSNode) -> ActionEdge:
        """L'action la moins simulée ; à égalité, la première essayée."""
        if root.untried_actions:
            edge = ActionEdge(root.untried_actions.pop())
            root.edges[edge.action] = edge
            return edge
        edges: Sequence[ActionEdge] = list(root.edges.values())
        return min(edges, key=lambda edge: edge.visits)
