"""Agent aléatoire : la référence la plus basse des expériences."""

from random import Random

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.core.actions import Action
from escape_mind.core.observation import Observation


class RandomAgent(BaseAgent):
    def __init__(self, seed: int | None = None) -> None:
        self._rng = Random(seed)

    def choose_action(self, observation: Observation) -> Action:
        return self._rng.choice(observation.available_actions)
