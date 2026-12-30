"""Données publiées par un agent pour expliquer sa décision.

Toutes les valeurs doivent provenir de simulations réellement effectuées. Sans rapport,
l'interface n'affiche rien.
"""

from dataclasses import dataclass

from escape_mind.core.actions import Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.position import Position


@dataclass(frozen=True, slots=True)
class ActionStats:
    """Bilan des simulations ayant commencé par ``action``.

    Les taux dépendent des mondes supposés et de la politique de simulation : ce sont des
    estimations, pas des garanties.
    """

    action: Action
    simulations: int
    success_rate: float
    mean_value: float
    #: Part des simulations terminées par une défaite (les autres ont été interrompues).
    defeat_rate: float = 0.0
    #: Écart-type de la valeur moyenne entre les mondes : plus il est grand, plus c'est incertain.
    deviation: float = 0.0
    #: Nombre de mondes dans lesquels l'action a été essayée.
    worlds: int = 0


@dataclass(frozen=True, slots=True)
class SimulatedFuture:
    """Une simulation réellement effectuée : première action, cases parcourues et issue."""

    action: Action
    path: tuple[Position, ...]
    status: GameStatus


@dataclass(frozen=True, slots=True)
class DecisionReport:
    chosen_action: Action
    action_stats: tuple[ActionStats, ...]
    determinizations: int
    #: Quelques trajectoires simulées représentatives, chacune étant une suite de cases.
    simulated_paths: tuple[tuple[Position, ...], ...] = ()
    computation_time_ms: float = 0.0
    #: Avertissements : mondes manquants, budget épuisé, décision de repli...
    messages: tuple[str, ...] = ()
    #: TOUTES les simulations de cette décision, quelle que soit leur première action.
    futures: tuple[SimulatedFuture, ...] = ()

    @property
    def total_simulations(self) -> int:
        return sum(stats.simulations for stats in self.action_stats)
