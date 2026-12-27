"""Mesures d'une partie et résumés statistiques."""

import csv
import time
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, fields
from math import comb, sqrt
from pathlib import Path
from statistics import fmean, median, stdev

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.core.enums import GameStatus
from escape_mind.core.environment import Environment
from escape_mind.core.events import EventType


@dataclass(frozen=True, slots=True)
class GameRecord:
    """Une ligne du fichier de résultats."""

    experiment: str
    agent: str
    difficulty: str
    seed: int
    determinizations: int
    iterations_per_world: int
    settings: str
    victory: bool
    defeat_cause: str
    turns: int
    moves: int
    remaining_energy: int
    traps_triggered: int
    keys_collected: int
    total_time_s: float
    mean_decision_ms: float
    median_decision_ms: float
    simulations: int


#: Champs remplis par ``play_and_measure`` ; les autres décrivent l'expérience.
MEASURES = tuple(f.name for f in fields(GameRecord))[7:]


def play_and_measure(environment: Environment, agent: BaseAgent, seed: int) -> dict:
    """Joue une partie en chronométrant chaque décision."""
    observation = environment.reset(seed)
    agent.start_episode()
    durations, simulations, keys = [], 0, 0
    while not observation.is_terminal:
        begin = time.perf_counter()
        action = agent.choose_action(observation)
        durations.append(1000 * (time.perf_counter() - begin))
        if agent.last_report is not None:
            simulations += agent.last_report.total_simulations
        observation = environment.step(action).observation
        keys += sum(event.type is EventType.KEY_COLLECTED for event in observation.events)
    cause = observation.defeat_cause
    return dict(
        victory=observation.status is GameStatus.VICTORY,
        defeat_cause=cause.value if cause else "",
        turns=observation.turn,
        moves=observation.moves,
        remaining_energy=observation.energy,
        traps_triggered=observation.traps_triggered,
        keys_collected=keys,
        total_time_s=round(sum(durations) / 1000, 3),
        mean_decision_ms=round(fmean(durations), 3),
        median_decision_ms=round(median(durations), 3),
        simulations=simulations,
    )


@dataclass(frozen=True, slots=True)
class Summary:
    games: int
    victories: int
    win_rate: float
    #: Intervalle de confiance à 95 % du taux de victoire (Wilson).
    low: float
    high: float
    #: Moyenne sur les victoires seulement ; ``None`` s'il n'y en a aucune.
    energy_when_won: float | None
    mean_turns: float
    turns_deviation: float
    mean_decision_ms: float
    median_decision_ms: float
    simulations_per_game: float


def summarize(records: Sequence[GameRecord]) -> Summary:
    if not records:
        raise ValueError("Aucune partie à résumer.")
    count, wins = len(records), [r for r in records if r.victory]
    low, high = wilson_interval(len(wins), count)
    turns = [r.turns for r in records]
    return Summary(
        games=count,
        victories=len(wins),
        win_rate=len(wins) / count,
        low=low,
        high=high,
        energy_when_won=fmean(r.remaining_energy for r in wins) if wins else None,
        mean_turns=fmean(turns),
        turns_deviation=stdev(turns) if count > 1 else 0.0,
        mean_decision_ms=1000 * sum(r.total_time_s for r in records) / sum(turns),
        median_decision_ms=median(r.median_decision_ms for r in records),
        simulations_per_game=fmean(r.simulations for r in records),
    )


def wilson_interval(successes: int, count: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalle de confiance d'une proportion, fiable même avec peu de parties."""
    rate, factor = successes / count, 1 + z * z / count
    center = (rate + z * z / (2 * count)) / factor
    margin = z * sqrt(rate * (1 - rate) / count + z * z / (4 * count * count)) / factor
    return max(0.0, center - margin), min(1.0, center + margin)


def sign_test(better: int, worse: int) -> float:
    """Probabilité (bilatérale) d'un partage au moins aussi déséquilibré entre agents équivalents."""
    total = better + worse
    tail = sum(comb(total, k) for k in range(min(better, worse) + 1)) / 2**total
    return min(1.0, 2 * tail)


def write_records(records: Iterable[GameRecord], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, [field.name for field in fields(GameRecord)])
        writer.writeheader()
        writer.writerows(asdict(record) for record in records)
    return path


def read_records(path: Path) -> list[GameRecord]:
    convert = {bool: lambda text: text == "True", int: int, float: float, str: str}
    with path.open(encoding="utf-8", newline="") as file:
        return [
            GameRecord(**{f.name: convert[f.type](row[f.name]) for f in fields(GameRecord)})
            for row in csv.DictReader(file)
        ]
