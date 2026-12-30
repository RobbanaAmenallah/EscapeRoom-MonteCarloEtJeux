import pytest

from escape_mind import Action, Environment, Observation
from escape_mind.agents import AGENTS, BaseAgent, RandomAgent
from escape_mind.experiments import run_episode


def test_base_agent_is_abstract():
    with pytest.raises(TypeError):
        BaseAgent()


def test_random_agent_finishes_a_game_with_legal_actions(difficulty):
    environment, agent = Environment(difficulty), RandomAgent(0)
    observation = environment.reset(1)
    while not observation.is_terminal:
        action = agent.choose_action(observation)
        assert action in observation.available_actions
        observation = environment.step(action).observation


def test_random_agent_is_reproducible():
    runs = [run_episode(Environment(), RandomAgent(7), 7) for _ in range(2)]
    assert runs[0] == runs[1]


def test_agents_only_receive_observations():
    received = []

    class Spy(BaseAgent):
        def start_episode(self):
            received.clear()

        def choose_action(self, observation):
            received.append(observation)
            return Action.WAIT

    stats = run_episode(Environment(), Spy(), 0)
    assert len(received) == stats.turns == 100
    assert all(type(item) is Observation for item in received)


def test_only_the_simulation_agents_publish_a_report():
    assert set(AGENTS) == {"random", "heuristic", "mcts", "flat", "ismcts"}
    observation = Environment().reset(0)
    for name in ("random", "heuristic"):
        agent = AGENTS[name](0)
        agent.choose_action(observation)
        assert agent.last_report is None
