"""Récompense de base, remplaçable par toute fonction ``RewardContext -> float``."""

from collections.abc import Callable
from typing import NamedTuple

from escape_mind.core.actions import Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.events import GameEvent


class RewardContext(NamedTuple):
    """Résumé d'une transition, limité à des informations publiques."""

    action: Action
    energy_before: int
    energy_after: int
    max_energy: int
    turn: int
    status: GameStatus
    events: tuple[GameEvent, ...]


RewardFunction = Callable[[RewardContext], float]

ENERGY_WEIGHT = 0.5
VICTORY_REWARD = 1.0
DEFEAT_REWARD = -1.0


def default_reward(context: RewardContext) -> float:
    """Variation d'énergie normalisée, plus un bonus de victoire ou un malus de défaite.

    La somme des termes d'énergie d'une partie vaut toujours
    ``0.5 * (énergie finale - énergie initiale) / énergie maximale`` : ramasser puis
    perdre de l'énergie ne permet donc pas d'accumuler artificiellement de la récompense.
    """
    reward = ENERGY_WEIGHT * (context.energy_after - context.energy_before) / context.max_energy
    if context.status is GameStatus.VICTORY:
        reward += VICTORY_REWARD
    elif context.status is GameStatus.DEFEAT:
        reward += DEFEAT_REWARD
    return reward
