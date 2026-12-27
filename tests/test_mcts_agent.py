"""Agent complet : décision, rapport, budget de temps, repli et remise à zéro."""

import threading
import time
from dataclasses import replace

import pytest
from conftest import RIGHT, make_state

from escape_mind import Difficulty, Environment, Terrain
from escape_mind.agents import HeuristicAgent, MCTSAgent, make_mcts_agent
from escape_mind.ai.config import AGGREGATIONS, ROLLOUT_POLICIES, MCTSConfig

SMALL = MCTSConfig(num_determinizations=4, iterations_per_world=12, seed=3)


@pytest.fixture
def observation(difficulty):
    return Environment(difficulty).reset(4)


def test_report_describes_the_real_computation(observation):
    agent = MCTSAgent(SMALL)
    action = agent.choose_action(observation)
    report = agent.get_last_decision_report()
    assert report is agent.last_report and report.chosen_action is action
    assert action in observation.available_actions
    assert report.determinizations == 4 and report.total_simulations == 4 * 12
    assert {s.action for s in report.action_stats} == set(observation.available_actions)
    assert report.computation_time_ms > 0
    assert 1 <= len(report.simulated_paths) <= 4
    assert all(path[0] == observation.position for path in report.simulated_paths)
    for stats in report.action_stats:
        assert stats.worlds == 4 and stats.simulations >= 4
        assert 0 <= stats.success_rate <= 1 and 0 <= stats.defeat_rate <= 1
        assert stats.success_rate + stats.defeat_rate <= 1 + 1e-9 and stats.deviation >= 0


@pytest.mark.parametrize("policy", ROLLOUT_POLICIES)
@pytest.mark.parametrize("aggregation", AGGREGATIONS)
def test_every_option_gives_a_legal_action(policy, aggregation):
    observation = Environment(Difficulty.EASY).reset(8)
    config = SMALL.with_changes(rollout_policy=policy, aggregation=aggregation)
    assert MCTSAgent(config).choose_action(observation) in observation.available_actions


def test_fixed_budget_is_reproducible():
    observation = Environment(Difficulty.MEDIUM).reset(4)
    reports = []
    for _ in range(2):
        agent = MCTSAgent(SMALL)
        agent.choose_action(observation)
        reports.append(replace(agent.last_report, computation_time_ms=0.0))
    assert reports[0] == reports[1]


def test_time_budget_is_respected():
    agent = make_mcts_agent(1, "avance", time_budget_ms=300)
    observation = Environment(Difficulty.EASY).reset(4)
    begin = time.perf_counter()
    assert agent.choose_action(observation) in observation.available_actions
    assert time.perf_counter() - begin < 1.5  # marge pour une machine chargée
    assert any("Budget de temps" in message for message in agent.last_report.messages)


def test_adjacent_visible_exit_is_taken():
    state = make_state(
        "#####\n#S.E#\n#####", num_doors=0, num_hidden_obstacles=0, num_energy_traps=0,
        num_probabilistic_traps=0, num_single_use_traps=0, num_hazard_zones=0,
        num_energy_bonuses=0, extra_passages=0,
    )
    agent = MCTSAgent(SMALL.with_changes(switch_threshold=None))
    observation = Environment.from_scenario(state).reset()
    assert agent.choose_action(observation) is RIGHT
    assert agent.last_report.determinizations == 4


def test_falls_back_on_the_heuristic_when_no_world_can_be_imagined():
    observation = Environment(Difficulty.EASY).reset(4)
    impossible = replace(observation, rules=replace(observation.rules, num_hidden_obstacles=60))
    agent = MCTSAgent(SMALL.with_changes(attempts_per_world=2))
    assert agent.choose_action(impossible) is HeuristicAgent(0).choose_action(impossible)
    assert agent.last_report.total_simulations == 0
    assert any("heuristique" in message for message in agent.last_report.messages)


def test_new_episode_forgets_the_previous_one():
    agent, environment = MCTSAgent(SMALL), Environment(Difficulty.EASY)
    observation = environment.reset(1)
    for _ in range(3):
        observation = environment.step(agent.choose_action(observation)).observation
    agent.start_episode()
    assert agent.last_report is None and agent.belief.observation is None and not agent._worlds
    fresh = Environment(Difficulty.EASY).reset(2)
    assert agent.choose_action(fresh) is MCTSAgent(SMALL).choose_action(fresh)


def test_cancellation_shortens_a_long_search():
    agent = MCTSAgent(SMALL.with_changes(iterations_per_world=10**7))
    observation = Environment(Difficulty.EASY).reset(1)
    thread = threading.Thread(target=agent.choose_action, args=(observation,))
    thread.start()
    time.sleep(0.4)
    agent.cancel()
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert agent.last_report.chosen_action in observation.available_actions


def test_heuristic_agent_goes_to_a_known_exit():
    state = make_state("#######\n#S..E##\n#######")
    environment = Environment.from_scenario(state)
    observation, agent = environment.reset(), HeuristicAgent(0)
    while not observation.is_terminal:
        observation = environment.step(agent.choose_action(observation)).observation
    assert observation.turn == 3
    assert observation.tile_at(observation.position).terrain is Terrain.EXIT
