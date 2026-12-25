"""Point d'entrée d'une partie réelle, avec ou sans interface graphique."""

import secrets
from dataclasses import dataclass
from random import Random

from escape_mind.config import CONFIGS, GameConfig
from escape_mind.core.actions import Action
from escape_mind.core.enums import Difficulty
from escape_mind.core.errors import EscapeMindError, NotResetError
from escape_mind.core.events import BLOCKING_EVENTS, GameEvent
from escape_mind.core.game_state import GameState
from escape_mind.core.observation import Observation, PlayerMemory
from escape_mind.core.reward import RewardFunction, default_reward
from escape_mind.core.transition import is_truncated, simulate_transition
from escape_mind.generation.maze_generator import generate_state


@dataclass(frozen=True, slots=True)
class PublicStepInfo:
    """Détails d'un tour, tous perceptibles par le joueur."""

    action: Action
    events: tuple[GameEvent, ...]
    energy_delta: int
    blocked: bool


@dataclass(frozen=True, slots=True)
class StepResult:
    """``terminated`` : victoire ou énergie épuisée. ``truncated`` : limite de tours."""

    observation: Observation
    reward: float
    terminated: bool
    truncated: bool
    info: PublicStepInfo


class Environment:
    """Partie réelle : détient l'état caché et ne publie que des observations.

    L'état, la mémoire et le générateur aléatoire sont privés (préfixe ``_``). Un agent
    ne reçoit jamais l'environnement lui-même, seulement une ``Observation``.
    """

    def __init__(
        self,
        config: GameConfig | Difficulty = Difficulty.EASY,
        reward_fn: RewardFunction = default_reward,
    ) -> None:
        self._config = CONFIGS[config] if isinstance(config, Difficulty) else config
        self._reward_fn = reward_fn
        self._scenario: GameState | None = None
        self._state: GameState | None = None
        self._observation: Observation | None = None
        self._seed = 0

    @classmethod
    def from_scenario(
        cls, scenario: GameState, reward_fn: RewardFunction = default_reward
    ) -> "Environment":
        """Environnement dont chaque ``reset`` rejoue le même monde écrit à la main."""
        environment = cls(scenario.config, reward_fn)
        environment._scenario = scenario.copy()
        return environment

    def reset(self, seed: int | None = None) -> Observation:
        """Démarre une nouvelle partie. Sans ``seed``, une graine secrète est tirée."""
        seed = secrets.randbits(32) if seed is None else seed
        if self._scenario is not None:
            state = self._scenario.copy()
        else:
            state = generate_state(self._config, seed)
        self._seed = seed
        self._state = state
        # Flux aléatoire distinct de celui du générateur et de ceux des simulations.
        self._rng = Random(f"escape-mind:dynamics:{seed}")
        self._memory = PlayerMemory(state.maze.rows, state.maze.cols)
        self._memory.update(state)
        self._observation = self._memory.observe(state)
        return self._observation

    def step(self, action: Action) -> StepResult:
        """Joue un tour. Lève une erreur, sans effet, si l'action ou le moment est invalide."""
        before = self._require_state()
        result = simulate_transition(before, action, self._rng, self._reward_fn)
        self._state = result.state
        self._memory.update(result.state, result.events)
        self._observation = self._memory.observe(result.state, result.events)
        info = PublicStepInfo(
            action=action,
            events=result.events,
            energy_delta=result.state.player.energy - before.player.energy,
            blocked=any(event.type in BLOCKING_EVENTS for event in result.events),
        )
        return StepResult(
            self._observation, result.reward, result.terminated, result.truncated, info
        )

    def get_observation(self) -> Observation:
        self._require_state()
        return self._observation

    def get_available_actions(self) -> tuple[Action, ...]:
        """Actions tentables d'après ce que le joueur connaît."""
        return self.get_observation().available_actions

    def is_terminal(self) -> bool:
        return self._require_state().is_terminal

    def is_truncated(self) -> bool:
        return is_truncated(self._require_state())

    def reveal_seed(self) -> int:
        """Graine de la partie, consultable seulement une fois celle-ci terminée."""
        if not self.is_terminal():
            raise EscapeMindError("La graine reste secrète tant que la partie est en cours.")
        return self._seed

    def _require_state(self) -> GameState:
        if self._state is None:
            raise NotResetError("Appelez reset() avant d'utiliser l'environnement.")
        return self._state
