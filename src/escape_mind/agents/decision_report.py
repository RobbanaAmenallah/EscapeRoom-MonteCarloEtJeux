"""Données qu'un agent MCTS pourra publier pour expliquer sa décision.

Aucune valeur n'est produite dans la partie 1 : l'affichage reste vide tant qu'un agent
ne fournit pas de vrai rapport.
"""

from dataclasses import dataclass

from escape_mind.core.actions import Action
from escape_mind.core.position import Position


@dataclass(frozen=True, slots=True)
class ActionStats:
    """Bilan des simulations ayant commencé par ``action``."""

    action: Action
    simulations: int
    success_rate: float
    mean_value: float


@dataclass(frozen=True, slots=True)
class DecisionReport:
    chosen_action: Action
    action_stats: tuple[ActionStats, ...]
    determinizations: int
    #: Quelques trajectoires simulées représentatives, chacune étant une suite de cases.
    simulated_paths: tuple[tuple[Position, ...], ...] = ()

    @property
    def total_simulations(self) -> int:
        return sum(stats.simulations for stats in self.action_stats)
