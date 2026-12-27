"""Évaluation d'une simulation interrompue avant la fin de la partie."""

from escape_mind.ai.config import RewardConfig
from escape_mind.ai.world_view import WorldView
from escape_mind.core.game_state import GameState

#: Un joueur qui découvre la carte marche environ deux fois plus que le trajet minimal.
EXPLORATION_OVERHEAD = 2.0


def estimated_success(state: GameState, view: WorldView) -> float:
    """Chances de réussite supposées, dans [0, 1].

    Compare l'énergie restante au trajet qui reste DANS CE MONDE HYPOTHÉTIQUE (clés et
    portes comprises). C'est une règle simple, pas une probabilité calibrée.
    """
    route = view.remaining_route(state)
    if route is None:
        return 0.0
    needed = EXPLORATION_OVERHEAD * max(1, route) * state.config.move_cost
    return min(1.0, state.player.energy / needed) if needed else 1.0


def evaluate_cutoff(state: GameState, view: WorldView, reward: RewardConfig) -> float:
    """Valeur future estimée : une interruption n'est donc pas comptée comme une défaite."""
    chance = estimated_success(state, view)
    return chance * reward.victory + (1.0 - chance) * reward.defeat
