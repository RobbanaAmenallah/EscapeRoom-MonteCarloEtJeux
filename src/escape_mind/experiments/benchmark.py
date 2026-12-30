"""Exécute des parties en parallèle, un processus par partie."""

from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass

from escape_mind.agents import AGENTS, BaseAgent, MCTSAgent, agent_seed
from escape_mind.ai.config import MCTSConfig
from escape_mind.core.enums import Difficulty
from escape_mind.core.environment import Environment
from escape_mind.experiments.metrics import MEASURES, GameRecord, play_and_measure


@dataclass(frozen=True, slots=True)
class AgentSpec:
    """Agent à évaluer. ``config`` est réservé à MCTS."""

    label: str
    kind: str
    config: MCTSConfig | None = None

    def build(self, maze_seed: int) -> BaseAgent:
        """Graine dérivée : l'agent ne reçoit pas celle du labyrinthe."""
        seed = agent_seed(maze_seed)
        if self.config is not None:
            return MCTSAgent(self.config.with_changes(seed=seed))
        return AGENTS[self.kind](seed)


@dataclass(frozen=True, slots=True)
class Job:
    experiment: str
    spec: AgentSpec
    difficulty: Difficulty
    seed: int


def describe_job(job: Job, **measures) -> GameRecord:
    """Ligne de résultat. Sans ``measures``, seule la description de la partie est remplie."""
    config = job.spec.config
    settings = "" if config is None else (
        f"rollout={config.rollout_policy} depth={config.rollout_depth} "
        f"C={config.exploration_constant} gamma={config.discount_factor} "
        f"aggregation={config.aggregation} threshold={config.switch_threshold} "
        f"keep_worlds={config.keep_worlds}"
        # Absent pour un arbre par monde : les CSV antérieurs restent réutilisables.
        + ("" if config.search == "tree" else f" search={config.search}")
    )
    empty = dict.fromkeys(MEASURES, 0)
    return GameRecord(
        experiment=job.experiment,
        agent=job.spec.label,
        difficulty=job.difficulty.value,
        seed=job.seed,
        determinizations=config.num_determinizations if config else 0,
        iterations_per_world=config.iterations_per_world if config else 0,
        settings=settings,
        **(empty | measures),
    )


def run_job(job: Job) -> GameRecord:
    environment, agent = Environment(job.difficulty), job.spec.build(job.seed)
    return describe_job(job, **play_and_measure(environment, agent, job.seed))


def run_jobs(jobs: Iterable[Job], workers: int = 1) -> Iterator[GameRecord]:
    """Résultats au fil de l'eau. Les processus se partagent la machine : comparer les temps
    de décision n'a de sens qu'entre configurations mesurées avec le même ``workers``."""
    jobs = list(jobs)
    if workers == 1:
        yield from map(run_job, jobs)
        return
    with ProcessPoolExecutor(workers) as pool:
        for future in as_completed([pool.submit(run_job, job) for job in jobs]):
            yield future.result()
