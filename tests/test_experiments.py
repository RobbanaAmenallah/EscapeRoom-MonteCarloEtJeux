"""Mesures, résumés et enregistrement des expériences."""

from dataclasses import replace

import pytest

from escape_mind import Difficulty
from escape_mind.ai.config import MCTSConfig
from escape_mind.experiments.benchmark import AgentSpec, Job, run_jobs
from escape_mind.experiments.comparison import EXPERIMENTS, _split_known, build_jobs
from escape_mind.experiments.metrics import (
    read_records, sign_test, summarize, wilson_interval, write_records,
)

TINY = MCTSConfig(num_determinizations=2, iterations_per_world=5)
SPECS = [AgentSpec("heuristique", "heuristic"), AgentSpec("MCTS", "mcts", TINY)]


@pytest.fixture(scope="module")
def records():
    return list(run_jobs(Job("essai", spec, Difficulty.EASY, seed) for spec in SPECS for seed in (1, 2)))


def test_records_describe_real_games(records):
    assert [(r.agent, r.seed) for r in records] == [
        ("heuristique", 1), ("heuristique", 2), ("MCTS", 1), ("MCTS", 2)
    ]
    for record in records:
        assert record.turns >= record.moves > 0 and record.total_time_s > 0
        assert record.simulations == (record.turns * 10 if record.agent == "MCTS" else 0)
        assert record.victory == (record.defeat_cause == "")
        assert not record.victory or record.keys_collected == 1


def test_records_survive_a_round_trip(records, tmp_path):
    assert read_records(write_records(records, tmp_path / "sous" / "essai.csv")) == records


def test_summary_is_computed_from_the_records(records):
    summary = summarize(records)
    assert summary.games == 4 and summary.victories == sum(r.victory for r in records)
    assert summary.low <= summary.win_rate <= summary.high
    won = [r.remaining_energy for r in records if r.victory]
    assert summary.energy_when_won == pytest.approx(sum(won) / len(won))
    with pytest.raises(ValueError):
        summarize([])


def test_wilson_interval_reference_values():
    assert wilson_interval(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-3)
    assert wilson_interval(0, 10)[0] == 0.0 and wilson_interval(10, 10)[1] == 1.0


def test_agents_are_compared_on_the_same_seeds():
    for name in EXPERIMENTS:
        seeds = {}
        for job in build_jobs(name, games=3):
            seeds.setdefault((job.spec.label, job.difficulty), []).append(job.seed)
        assert len(seeds) >= 2
        for (_, difficulty), values in seeds.items():
            assert values == next(v for (_, d), v in seeds.items() if d is difficulty)


def test_equal_budget_experiment_really_uses_equal_budgets():
    budgets = {
        job.spec.config.num_determinizations * job.spec.config.iterations_per_world
        for job in build_jobs("determinizations", games=1) if job.spec.config
    }
    assert len(budgets) == 1


def test_known_games_are_reused_under_a_new_name(tmp_path):
    jobs = build_jobs("agents", games=1, levels=[Difficulty.EASY])[:2]  # aléatoire, heuristique
    write_records(run_jobs(jobs), tmp_path / "agents.csv")
    found, missing = _split_known(jobs + build_jobs("decision", games=1)[:1], tmp_path)
    assert [r.agent for r in found] == ["Aléatoire", "Heuristique"] and len(missing) == 1


def test_plots_are_drawn_from_recorded_games(records, tmp_path):
    plots = pytest.importorskip("escape_mind.experiments.plots", exc_type=ImportError)
    played = [replace(r, agent="Heuristique") for r in records]
    write_records(played, tmp_path / "agents.csv")
    files = plots.plot_all(tmp_path, tmp_path)
    assert files and all(file.stat().st_size > 5000 for file in files)


def test_sign_test_matches_known_values():
    assert sign_test(0, 0) == 1 and sign_test(3, 3) == 1
    assert sign_test(0, 5) == sign_test(5, 0) == pytest.approx(2 / 32)
