"""Structure de l'arbre MCTS.

Une action peut avoir plusieurs issues (piège probabiliste, ennemis). L'arbre alterne donc :

    MCTSNode (décision) ──▶ ActionEdge (statistiques de l'action) ──▶ un MCTSNode par issue
"""

from dataclasses import dataclass, field
from math import log, sqrt

from escape_mind.ai.config import RewardConfig
from escape_mind.core.actions import Action
from escape_mind.core.game_state import GameState


@dataclass(slots=True, eq=False)
class ActionEdge:
    """Une action essayée depuis un nœud. Ses statistiques moyennent toutes ses issues."""

    action: Action
    visits: int = 0
    total_reward: float = 0.0
    #: Issue publique (événements, énergie) -> {ennemis: nœud successeur}.
    outcomes: dict[tuple, dict[tuple, "MCTSNode"]] = field(default_factory=dict)

    @property
    def mean_reward(self) -> float:
        """Q = récompense cumulée / nombre de visites."""
        if self.visits == 0:
            raise ValueError("Une action sans visite n'a pas de valeur moyenne.")
        return self.total_reward / self.visits

    def children(self) -> list["MCTSNode"]:
        return [node for group in self.outcomes.values() for node in group.values()]


@dataclass(slots=True, eq=False)
class MCTSNode:
    """État hypothétique où l'agent doit choisir une action."""

    state: GameState
    parent: "MCTSNode | None" = None
    action: Action | None = None
    untried_actions: list[Action] = field(default_factory=list)
    edges: dict[Action, ActionEdge] = field(default_factory=dict)
    visits: int = 0
    total_reward: float = 0.0

    @property
    def is_terminal(self) -> bool:
        return self.state.is_terminal

    @property
    def mean_reward(self) -> float:
        if self.visits == 0:
            raise ValueError("Un nœud sans visite n'a pas de valeur moyenne.")
        return self.total_reward / self.visits

    def select_edge(self, exploration: float, reward: RewardConfig) -> ActionEdge:
        """Action maximisant UCT = Q + C * sqrt(ln(N) / n), avec Q ramené dans [0, 1].

        Une action sans visite est prioritaire (UCT infini). À égalité, la première action
        essayée l'emporte : l'ordre des essais dépend de la graine, donc reste reproductible.
        """
        log_visits = log(max(1, self.visits))
        best, best_score = None, float("-inf")
        for edge in self.edges.values():
            if edge.visits == 0:
                return edge
            score = reward.normalize(edge.total_reward / edge.visits)
            score += exploration * sqrt(log_visits / edge.visits)
            if score > best_score:
                best, best_score = edge, score
        if best is None:
            raise ValueError("Aucune action à sélectionner dans ce nœud.")
        return best
