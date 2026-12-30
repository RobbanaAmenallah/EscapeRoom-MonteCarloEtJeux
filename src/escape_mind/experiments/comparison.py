"""Expériences prêtes à l'emploi, résultats bruts en CSV et tableaux de synthèse.

    python -m escape_mind.experiments.comparison agents --games 30 --workers 8
    python -m escape_mind.experiments.comparison --list

Chaque expérience compare ses agents sur les MÊMES graines. Les graines d'évaluation
commencent à ``EVALUATION_SEEDS`` ; celles à partir de ``TUNING_SEEDS`` ont servi à régler les
paramètres et ne doivent pas être utilisées pour conclure.
"""

import argparse
import sys
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from escape_mind.ai.config import PROFILES
from escape_mind.core.enums import LEVELS, Difficulty
from escape_mind.experiments.benchmark import AgentSpec, Job, describe_job, run_jobs
from escape_mind.experiments.metrics import (
    GameRecord,
    read_records,
    sign_test,
    summarize,
    write_records,
)

EVALUATION_SEEDS = 0
TUNING_SEEDS = 10_000
DEFAULT_OUTPUT = Path("results") / "ia"

#: Toutes les variantes partent du profil standard, et ne changent qu'un paramètre.
BASE = PROFILES["standard"]
BUDGET = BASE.num_determinizations * BASE.iterations_per_world


def _mcts(label: str, **changes) -> AgentSpec:
    return AgentSpec(label, "mcts", BASE.with_changes(**changes))


def _split(worlds: int) -> AgentSpec:
    return _mcts(
        f"{worlds} monde{'s' if worlds > 1 else ''}",
        num_determinizations=worlds, iterations_per_world=BUDGET // worlds,
    )


def _searches(worlds: int, iterations: int) -> tuple[AgentSpec, ...]:
    """Les trois recherches avec exactement les mêmes mondes et le même budget."""
    return tuple(
        _mcts(f"{label} {worlds} × {iterations}", num_determinizations=worlds,
              iterations_per_world=iterations, search=search)
        for label, search in (
            ("MCTS", "tree"), ("Monte Carlo à plat", "flat"), ("ISMCTS", "information_set")
        )
    )


HEURISTIC = AgentSpec("Heuristique", "heuristic")
MEDIUM = (Difficulty.MEDIUM,)

#: Nom -> (question posée, agents, niveaux).
EXPERIMENTS: dict[str, tuple[str, tuple[AgentSpec, ...], tuple[Difficulty, ...]]] = {
    "agents": (
        "Les quatre agents, par difficulté",
        (
            AgentSpec("Aléatoire", "random"), HEURISTIC,
            _mcts("MCTS, 1 monde", num_determinizations=1, iterations_per_world=BUDGET),
            _mcts("MCTS, plusieurs mondes"),
        ),
        LEVELS,
    ),
    "determinizations": (
        "Nombre de mondes, à budget total de simulations égal",
        tuple(_split(worlds) for worlds in (1, 5, 15, 30)),
        MEDIUM,
    ),
    "budget": (
        "Simulations par monde, à nombre de mondes égal",
        tuple(
            _mcts(f"{n} par monde", iterations_per_world=n)
            for n in (BASE.iterations_per_world // 2, BASE.iterations_per_world,
                      2 * BASE.iterations_per_world)
        ),
        MEDIUM,
    ),
    "exploration": (
        "Constante d'exploration C",
        tuple(
            _mcts(f"C = {c:g}".replace(".", ","), exploration_constant=c)
            for c in (0.1, BASE.exploration_constant, 1.414)
        ),
        MEDIUM,
    ),
    "rollouts": (
        "Politique de simulation",
        tuple(
            _mcts(label, rollout_policy=policy)
            for label, policy in (
                ("Aléatoire", "random"), ("Heuristique", "heuristic"), ("Informée", "informed")
            )
        ),
        MEDIUM,
    ),
    "decision": (
        "Effet de chaque choix de conception",
        (
            _mcts("Réglage retenu"),
            _mcts("Sans seuil (PIMC pur)", switch_threshold=None),
            _mcts("Actualisation 0,99", discount_factor=0.99),
            _mcts("Mondes retirés à chaque tour", keep_worlds=False),
        ),
        MEDIUM,
    ),
    "search": (
        "Avec ou sans arbre, à 180 simulations par décision",
        (HEURISTIC, *_searches(30, 6)),
        MEDIUM,
    ),
    "deep_search": (
        "Avec ou sans arbre, à 1 000 simulations par décision",
        (HEURISTIC, _mcts("MCTS 5 × 36", num_determinizations=5, iterations_per_world=36),
         *_searches(5, 200)),
        MEDIUM,
    ),
    "three_doors": (
        "Mode « Trois portes », à 180 simulations par décision",
        (HEURISTIC, *_searches(30, 6)),
        (Difficulty.THREE_DOORS,),
    ),
}


#: Agent auquel les autres sont comparés, labyrinthe par labyrinthe.
PAIRED_WITH = {
    "agents": "Heuristique",
    "determinizations": "30 mondes",
    "budget": f"{BASE.iterations_per_world} par monde",
    "exploration": f"C = {BASE.exploration_constant:g}".replace(".", ","),
    "rollouts": "Heuristique",
    "decision": "Réglage retenu",
    "search": "MCTS 30 × 6",
    "deep_search": "MCTS 5 × 200",
    "three_doors": "MCTS 30 × 6",
}


def build_jobs(
    name: str, games: int, first_seed: int = EVALUATION_SEEDS,
    levels: Sequence[Difficulty] = tuple(Difficulty),
) -> list[Job]:
    _, specs, difficulties = EXPERIMENTS[name]
    return [
        Job(name, spec, difficulty, seed)
        for difficulty in difficulties
        if difficulty in levels
        for seed in range(first_seed, first_seed + games)
        for spec in specs
    ]


def _identity(record: GameRecord) -> tuple:
    """Deux parties de même identité sont la même expérience, quel que soit son nom."""
    kind = record.settings or record.agent
    return (kind, record.determinizations, record.iterations_per_world, record.difficulty, record.seed)


def _split_known(jobs: list[Job], folder: Path) -> tuple[list[GameRecord], list[Job]]:
    """Sépare les parties déjà enregistrées (même agent, même labyrinthe) de celles à jouer."""
    known = {_identity(r): r for path in sorted(folder.glob("*.csv")) for r in read_records(path)}
    found, missing = [], []
    for job in jobs:
        record = known.get(_identity(describe_job(job)))
        if record is None:
            missing.append(job)
        else:
            found.append(replace(record, experiment=job.experiment, agent=job.spec.label))
    return found, missing


def group(records: Sequence[GameRecord]) -> dict[tuple[str, str], list[GameRecord]]:
    """(niveau, agent) -> parties, dans l'ordre des graines."""
    groups: dict[tuple[str, str], list[GameRecord]] = defaultdict(list)
    for record in sorted(records, key=lambda r: r.seed):
        groups[record.difficulty, record.agent].append(record)
    return groups


def summary_table(name: str, records: Sequence[GameRecord]) -> str:
    """Tableau Markdown, utilisé tel quel dans la documentation."""
    _, specs, difficulties = EXPERIMENTS[name]
    groups = group(records)
    lines = [
        "| Niveau | Agent | Parties | Victoires | IC 95 % | Énergie (victoires) | Tours"
        " | Décision moy. / méd. (ms) | Simulations / partie |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for difficulty in difficulties:
        for spec in specs:
            played = groups.get((difficulty.value, spec.label))
            if not played:
                continue
            s = summarize(played)
            energy = "–" if s.energy_when_won is None else f"{s.energy_when_won:.0f}"
            lines.append(
                f"| {difficulty.value} | {spec.label} | {s.games} | {s.win_rate:.0%}"
                f" | {s.low:.0%} – {s.high:.0%} | {energy}"
                f" | {s.mean_turns:.0f} ± {s.turns_deviation:.0f}"
                f" | {s.mean_decision_ms:.0f} / {s.median_decision_ms:.0f}"
                f" | {f'{s.simulations_per_game:,.0f}'.replace(',', ' ')} |"
            )
    return "\n".join(lines)


def paired_table(name: str, records: Sequence[GameRecord], reference: str) -> str:
    """Compare chaque agent à ``reference`` labyrinthe par labyrinthe (test des signes exact).

    Les parties communes sont jouées sur la même graine : seules celles où un seul des deux gagne
    renseignent sur l'écart. ``p`` est la probabilité d'un partage au moins aussi déséquilibré
    si les deux agents se valaient.
    """
    _, specs, difficulties = EXPERIMENTS[name]
    groups = group(records)
    lines = [
        f"| Niveau | Agent | Gagne seul | {reference} gagne seul | p |",
        "|---|---|---:|---:|---:|",
    ]
    for difficulty in difficulties:
        base = {r.seed: r.victory for r in groups.get((difficulty.value, reference), ())}
        for spec in specs:
            played = groups.get((difficulty.value, spec.label), ())
            if spec.label == reference or not played:
                continue
            common = [(r.victory, base[r.seed]) for r in played if r.seed in base]
            better = sum(mine and not other for mine, other in common)
            worse = sum(other and not mine for mine, other in common)
            p = f"{sign_test(better, worse):.3f}".replace(".", ",")
            lines.append(f"| {difficulty.value} | {spec.label} | {better} | {worse} | {p} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("names", nargs="*", metavar="expérience", help=", ".join(EXPERIMENTS))
    parser.add_argument("--list", action="store_true", help="décrire les expériences")
    parser.add_argument("--games", type=int, default=30, help="parties par agent et par niveau")
    parser.add_argument("--workers", type=int, default=4, help="processus en parallèle")
    parser.add_argument("--first-seed", type=int, default=EVALUATION_SEEDS)
    parser.add_argument(
        "--levels", nargs="+", choices=[d.value for d in Difficulty],
        default=[d.value for d in Difficulty],
    )
    parser.add_argument(
        "--reuse", action="store_true",
        help="compléter les CSV existants sans rejouer les parties déjà enregistrées",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    for name in arguments.names:
        if name not in EXPERIMENTS:
            parser.error(f"expérience inconnue : {name}")
    if arguments.list or not arguments.names:
        for name, (question, specs, _) in EXPERIMENTS.items():
            print(f"{name:<18}{question} : {', '.join(spec.label for spec in specs)}")
        return
    sys.stdout.reconfigure(encoding="utf-8")
    for name in arguments.names:
        levels = [Difficulty(level) for level in arguments.levels]
        jobs = build_jobs(name, arguments.games, arguments.first_seed, levels)
        begin, records = time.perf_counter(), []
        path = arguments.output / f"{name}.csv"
        if arguments.reuse:
            records, jobs = _split_known(jobs, arguments.output)
            if path.exists():
                ours = {_identity(r) for r in records}
                records += [r for r in read_records(path) if _identity(r) not in ours]
        for record in run_jobs(jobs, arguments.workers):
            records.append(record)
            write_records(records, path)  # rien n'est perdu si l'on interrompt l'expérience
        records.sort(key=lambda r: (r.difficulty, r.seed, r.agent))
        write_records(records, path)
        print(f"\n{EXPERIMENTS[name][0]} — {time.perf_counter() - begin:.0f} s, {path}\n")
        print(summary_table(name, records), flush=True)
        reference = PAIRED_WITH.get(name)
        if reference:
            print("\n" + paired_table(name, records, reference), flush=True)


if __name__ == "__main__":
    main()
