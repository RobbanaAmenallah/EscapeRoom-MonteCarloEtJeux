"""Parties automatiques sans interface, statistiques et export des résultats."""

import csv
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.core.enums import GameStatus
from escape_mind.core.environment import Environment


@dataclass(frozen=True, slots=True)
class EpisodeStats:
    seed: int
    config: str
    victory: bool
    defeat_cause: str
    remaining_energy: int
    turns: int
    moves: int
    traps_triggered: int
    total_reward: float


def run_episode(environment: Environment, agent: BaseAgent, seed: int) -> EpisodeStats:
    """Joue une partie complète. L'agent ne reçoit que des observations."""
    observation = environment.reset(seed)
    agent.start_episode()
    total_reward = 0.0
    while not observation.is_terminal:
        result = environment.step(agent.choose_action(observation))
        observation = result.observation
        total_reward += result.reward
    cause = observation.defeat_cause
    return EpisodeStats(
        seed=seed,
        config=observation.rules.name,
        victory=observation.status is GameStatus.VICTORY,
        defeat_cause=cause.value if cause else "",
        remaining_energy=observation.energy,
        turns=observation.turn,
        moves=observation.moves,
        traps_triggered=observation.traps_triggered,
        total_reward=round(total_reward, 6),
    )


def export_stats(stats: Iterable[EpisodeStats], path: str | Path) -> Path:
    """Écrit les résultats en CSV ou en JSON, selon l'extension du fichier."""
    path = Path(path)
    rows = [asdict(episode) for episode in stats]
    if path.suffix not in (".csv", ".json"):
        raise ValueError("Le fichier d'export doit se terminer par .csv ou .json.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".json":
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, [field.name for field in fields(EpisodeStats)])
            writer.writeheader()
            writer.writerows(rows)
    return path
