"""Environnement réel et moteur de simulation."""

import json
import os
import subprocess
import sys
from pathlib import Path
from random import Random

import pytest

from escape_mind import (
    Action,
    Difficulty,
    Environment,
    GameState,
    Position,
    advance_in_place,
    available_actions,
    build_hypothetical_state,
    find_inconsistencies,
    simulate_transition,
)
from escape_mind.agents import RandomAgent
from escape_mind.core.errors import GameOverError, InvalidActionError, NotResetError
from escape_mind.entities import HiddenObstacle, Trap
from escape_mind.experiments import export_stats, run_episode
from escape_mind.generation.scenario import REFERENCE_SCENARIO

from conftest import DOWN, LEFT, RIGHT, UP, WAIT, make_env, make_state, play

ROOT = Path(__file__).resolve().parent.parent


def test_environment_must_be_reset_first():
    environment = Environment()
    for call in (environment.get_observation, environment.is_terminal):
        with pytest.raises(NotResetError):
            call()
    with pytest.raises(NotResetError):
        environment.step(WAIT)


def test_same_seed_and_actions_give_the_same_game(difficulty):
    first, second = Environment(difficulty), Environment(difficulty)
    assert first.reset(5) == second.reset(5)
    rng = Random(0)
    while not first.is_terminal():
        action = rng.choice(first.get_available_actions())
        assert first.step(action) == second.step(action)


def test_reference_scenario_can_be_won():
    environment = make_env(REFERENCE_SCENARIO)
    actions = [DOWN, DOWN, UP, UP, RIGHT, RIGHT, DOWN, DOWN, RIGHT, RIGHT, UP, UP]
    actions += [RIGHT, RIGHT] + [DOWN] * 6
    result = play(environment, *actions)
    assert result.terminated
    assert result.observation.status.value == "victory"
    assert result.observation.energy == 100 - 20 + 13 - 8  # 87 + 20 plafonné à 100 : gain de 13


def test_simulation_does_not_modify_the_given_state():
    state = make_state("####### #SaA!E# #+O...# #######")
    before = GameState.copy(state)
    rng = Random(0)
    for action in Action:
        simulate_transition(state, action, rng)
    assert state == before


def test_simulated_branches_are_independent():
    root = make_state("####### #SaA!E# #+....# #######")
    left = simulate_transition(root, RIGHT, Random(0)).state
    right = simulate_transition(root, DOWN, Random(0)).state
    right_before = GameState.copy(right)
    for action in (RIGHT, RIGHT, RIGHT):
        left = simulate_transition(left, action, Random(0)).state
    assert right == right_before
    assert left.player.status.value == "victory"
    assert left.entities[Position(1, 3)].is_open and not right.entities[Position(1, 3)].is_open


def test_simulation_is_reproducible():
    state = make_state("######## #S?M..E# #......# ########")

    def rollout(seed):
        rng, current, trace = Random(seed), state.copy(), []
        while not current.is_terminal:
            result = simulate_transition(current, rng.choice(available_actions(current)), rng)
            current = result.state
            trace.append((current.copy(), result.reward, result.events))
        return trace

    assert rollout(1) == rollout(1)
    assert rollout(1) != rollout(2)


def test_real_game_and_simulation_share_the_same_rules(difficulty):
    environment = Environment(difficulty)
    environment.reset(8)
    shadow = environment._state.copy()
    shadow_rng = Random()
    shadow_rng.setstate(environment._rng.getstate())
    chooser = Random(8)
    while not environment.is_terminal():
        action = chooser.choice(environment.get_available_actions())
        real = environment.step(action)
        simulated = simulate_transition(shadow, action, shadow_rng)
        shadow = simulated.state
        assert shadow == environment._state
        assert (simulated.reward, simulated.events) == (real.reward, real.info.events)
        assert (simulated.terminated, simulated.truncated) == (real.terminated, real.truncated)


def test_in_place_and_copying_transitions_agree():
    state = make_state("######## #S?M+.E# #..^...# ########")
    in_place, rng_a, rng_b, chooser = state.copy(), Random(3), Random(3), Random(3)
    while not state.is_terminal:
        action = chooser.choice(available_actions(state))
        result = simulate_transition(state, action, rng_a)
        assert advance_in_place(in_place, action, rng_b) == result.events
        state = result.state
        assert state == in_place


def test_simulations_do_not_affect_the_real_game():
    environment = make_env(REFERENCE_SCENARIO)
    real_before, observation = GameState.copy(environment._state), environment.get_observation()
    hypothetical = build_hypothetical_state(
        observation, make_state(REFERENCE_SCENARIO).maze, {}, ()
    )
    rng_state, rng = environment._rng.getstate(), Random(1)
    for _ in range(50):
        if hypothetical.is_terminal:
            break
        action = rng.choice(available_actions(hypothetical))
        hypothetical = simulate_transition(hypothetical, action, rng).state
    assert environment._state == real_before
    assert environment._rng.getstate() == rng_state


def test_simulation_rejects_invalid_calls():
    state = make_state("#### #SE# ####")
    with pytest.raises(InvalidActionError):
        simulate_transition(state, "move_right", Random(0))
    finished = simulate_transition(state, RIGHT, Random(0)).state
    with pytest.raises(GameOverError):
        simulate_transition(finished, WAIT, Random(0))
    assert available_actions(finished) == ()


def test_hypothetical_state_consistency_check(difficulty):
    environment = Environment(difficulty)
    observation = environment.reset(2)
    real = environment._state
    rebuilt = build_hypothetical_state(observation, real.maze, real.entities, real.enemies)
    assert rebuilt == real
    assert find_inconsistencies(rebuilt, observation) == ()

    rebuilt.player.energy -= 1
    assert find_inconsistencies(rebuilt, observation)


def test_consistency_check_uses_visited_and_inspected_cells():
    environment = make_env("####### #S...E# #######")
    observation = play(environment, RIGHT, Action.INSPECT, LEFT).observation
    maze = make_state("####### #S...E# #######").maze
    trap = make_state("###### #S^.E# ######").entities[Position(1, 2)]
    assert isinstance(trap, Trap)

    def problems(entities):
        return find_inconsistencies(build_hypothetical_state(observation, maze, entities), observation)

    assert problems({}) == ()
    assert problems({Position(1, 4): HiddenObstacle()}) == ()  # vue mais pas inspectée
    assert problems({Position(1, 3): trap})  # case inspectée
    assert problems({Position(1, 2): HiddenObstacle()})  # case traversée


def test_custom_reward_function_is_used_everywhere():
    def reward_fn(context):
        return float(context.turn * 10)

    state = make_state("##### #S.E# #####")
    environment = Environment.from_scenario(state, reward_fn)
    environment.reset(0)
    assert play(environment, WAIT, WAIT).reward == 20.0
    assert simulate_transition(state, WAIT, Random(0), reward_fn).reward == 10.0


def test_engine_runs_without_pygame():
    code = (
        "import sys; sys.modules['pygame'] = None\n"
        "from escape_mind import Environment\n"
        "from escape_mind.agents import RandomAgent\n"
        "from escape_mind.experiments import run_episode\n"
        "print(run_episode(Environment(), RandomAgent(0), 1).turns > 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert result.stdout.strip() == "True", result.stderr


def test_only_the_ui_package_mentions_pygame():
    package = ROOT / "src" / "escape_mind"
    for path in package.rglob("*.py"):
        if path.parent.name != "ui":
            assert "import pygame" not in path.read_text(encoding="utf-8"), path


def test_statistics_export(tmp_path):
    stats = [run_episode(Environment(Difficulty.EASY), RandomAgent(0), seed) for seed in range(3)]
    data = json.loads(export_stats(stats, tmp_path / "r" / "out.json").read_text("utf-8"))
    assert [row["seed"] for row in data] == [0, 1, 2]
    lines = export_stats(stats, tmp_path / "out.csv").read_text("utf-8").splitlines()
    assert len(lines) == 4 and lines[0].startswith("seed,config,victory")
    with pytest.raises(ValueError):
        export_stats(stats, tmp_path / "out.txt")
