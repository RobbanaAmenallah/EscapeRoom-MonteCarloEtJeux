"""ESCAPE MIND : API publique du moteur, utilisable sans Pygame."""

from escape_mind.config import CONFIGS, GameConfig
from escape_mind.core.actions import Action
from escape_mind.core.enums import (
    DefeatCause,
    Difficulty,
    EntityType,
    GameStatus,
    Terrain,
    TrapKind,
    Visibility,
)
from escape_mind.core.environment import Environment, PublicStepInfo, StepResult
from escape_mind.core.events import EventType, GameEvent
from escape_mind.core.game_state import GameState
from escape_mind.core.hypothetical import build_hypothetical_state, find_inconsistencies
from escape_mind.core.maze import Maze
from escape_mind.core.observation import EnemyObservation, Observation, TileObservation
from escape_mind.core.position import Position
from escape_mind.core.reward import RewardContext, default_reward
from escape_mind.core.transition import (
    SimulationResult,
    advance_in_place,
    available_actions,
    simulate_transition,
)

__all__ = [
    "CONFIGS", "Action", "DefeatCause", "Difficulty", "EnemyObservation", "EntityType",
    "Environment", "EventType", "GameConfig", "GameEvent", "GameState", "GameStatus", "Maze",
    "Observation", "Position", "PublicStepInfo", "RewardContext", "SimulationResult",
    "StepResult", "Terrain", "TileObservation", "TrapKind", "Visibility", "advance_in_place",
    "available_actions", "build_hypothetical_state", "default_reward", "find_inconsistencies",
    "simulate_transition",
]
