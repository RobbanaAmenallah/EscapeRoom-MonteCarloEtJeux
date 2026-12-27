"""Rollouts : arrêt, copie, et absence d'exploitation des éléments cachés."""

from random import Random

import pytest
from conftest import RIGHT, make_state

from escape_mind import (
    CONFIGS, Difficulty, Environment, GameStatus, Position, available_actions,
)
from escape_mind.agents import HeuristicAgent
from escape_mind.ai.config import ROLLOUT_POLICIES, MCTSConfig, RewardConfig
from escape_mind.ai.evaluation import estimated_success, evaluate_cutoff
from escape_mind.ai.rollout import run_rollout
from escape_mind.ai.world_view import WorldView, seen_cells
from escape_mind.core.reward import RewardContext, default_reward
from escape_mind.core.transition import advance_in_place
from escape_mind.core.visibility import cells_in_sight
from escape_mind.generation.maze_generator import generate_state

EXACT = MCTSConfig(rollout_epsilon=0.0, rollout_noise=0.0, rollout_depth=300)


def rollout(state, config=EXACT, seen=None, seed=0):
    if seen is None:
        seen = cells_in_sight(state, state.player.position, state.config.vision_radius)
    view = WorldView(state, frozenset(seen))
    return run_rollout(state, view, set(seen), config, Random(seed))


@pytest.mark.parametrize("policy", ROLLOUT_POLICIES)
def test_rollouts_stop_and_do_not_modify_the_state(difficulty, policy):
    state = generate_state(CONFIGS[difficulty], 1)
    before = state.copy()
    finished = rollout(state, MCTSConfig(rollout_policy=policy, rollout_depth=1000))
    assert finished.status is not GameStatus.RUNNING
    short = rollout(state, MCTSConfig(rollout_policy=policy, rollout_depth=5))
    assert short.steps == 5 and short.status is GameStatus.RUNNING
    assert state == before
    assert -1.5 <= short.value <= 1.5


def test_heuristic_rollout_plays_like_the_heuristic_agent():
    """Même politique : sans hasard, le rollout du vrai monde suit la vraie partie."""
    environment, agent = Environment(CONFIGS[Difficulty.EASY]), HeuristicAgent(0)
    wins = 0
    for seed in range(20):
        observation = environment.reset(seed)
        while not observation.is_terminal:
            observation = environment.step(agent.choose_action(observation)).observation
        result = rollout(generate_state(CONFIGS[Difficulty.EASY], seed))
        wins += (result.status is GameStatus.VICTORY) == (observation.status is GameStatus.VICTORY)
    assert wins >= 18


def test_heuristic_rollout_walks_into_an_unrevealed_trap_but_avoids_a_known_one():
    text = "#######\n#S.^.E#\n#.###.#\n#.....#\n#######"
    trap = Position(1, 3)
    hidden = make_state(text)
    everything = {Position(r, c) for r in range(5) for c in range(7)}
    assert trap in rollout(hidden, seen=everything).path
    known = make_state(text)
    known.entities[trap] = known.entities[trap].reveal()
    result = rollout(known, seen=everything)
    assert trap not in result.path and result.status is GameStatus.VICTORY


def test_heuristic_rollout_ignores_where_the_unseen_exit_is():
    """Deux mondes identiques en vue, sorties opposées : le début du trajet est le même."""
    paths = []
    for row in ("#E.....S......#", "#......S.....E#"):
        state = make_state(f"{'#' * 15}\n{row}\n{'#' * 15}")
        paths.append(rollout(state).path[:4])
        informed = rollout(state, EXACT.with_changes(rollout_policy="informed"))
        assert informed.steps == state.maze.start.manhattan(state.maze.exit)
    assert paths[0] == paths[1]


def test_informed_rollout_follows_the_shortest_route():
    state = make_state("#########\n#S.a#...#\n#.###.#.#\n#...A.#E#\n#########")
    view = WorldView(state, frozenset())
    route = view.remaining_route(state)
    result = rollout(state, EXACT.with_changes(rollout_policy="informed"))
    assert result.status is GameStatus.VICTORY and result.steps == route


def test_unfinished_simulation_is_not_a_defeat():
    state = make_state("#######\n#S...E#\n#######")
    view = WorldView(state, frozenset())
    assert estimated_success(state, view) == 1.0
    assert evaluate_cutoff(state, view, RewardConfig()) == 1.0
    state.player.energy = 4  # juste assez pour le trajet direct, pas pour explorer
    assert 0.0 < estimated_success(state, view) < 1.0
    isolated = make_state("#######\n#S#..E#\n#######")
    assert estimated_success(isolated, WorldView(isolated, frozenset())) == 0.0


def test_cached_sight_matches_the_engine(difficulty):
    state = generate_state(CONFIGS[difficulty], 3)
    view, rng = WorldView(state, frozenset()), Random(0)
    for _ in range(80):
        if state.is_terminal:
            break
        expected = cells_in_sight(state, state.player.position, state.config.vision_radius)
        assert view.cells_in_sight(state) == set(expected)
        advance_in_place(state, rng.choice(available_actions(state)), rng)


def test_default_reward_config_matches_the_engine():
    for status in GameStatus:
        context = RewardContext(RIGHT, 50, 38, 100, 4, status, ())
        assert RewardConfig()(context) == default_reward(context)


def test_seen_cells_come_from_the_observation():
    observation = Environment().reset(1)
    known = seen_cells(observation)
    assert observation.position in known and len(known) < observation.rows * observation.cols
