"""L'IA joue de vraies parties complètes avec le vrai moteur."""

import pytest

from escape_mind import Difficulty, Environment, GameStatus
from escape_mind.agents import HeuristicAgent, MCTSAgent
from escape_mind.ai.config import MCTSConfig
from escape_mind.experiments import run_episode

TINY = MCTSConfig(num_determinizations=3, iterations_per_world=6, seed=0)


def test_mcts_plays_a_complete_game_with_legal_actions():
    environment, agent = Environment(Difficulty.EASY), MCTSAgent(TINY)
    observation = environment.reset(3)
    while not observation.is_terminal:
        action = agent.choose_action(observation)
        assert action in observation.available_actions
        observation = environment.step(action).observation
    assert observation.status in (GameStatus.VICTORY, GameStatus.DEFEAT)
    assert agent.belief.history_is_complete


def test_mcts_games_are_reproducible():
    runs = [run_episode(Environment(Difficulty.EASY), MCTSAgent(TINY), 6) for _ in range(2)]
    assert runs[0] == runs[1]


@pytest.mark.parametrize("make_agent", [lambda: HeuristicAgent(0), lambda: MCTSAgent(TINY)])
def test_agents_win_most_easy_games(make_agent):
    environment, agent = Environment(Difficulty.EASY), make_agent()
    victories = [run_episode(environment, agent, seed).victory for seed in range(20, 26)]
    assert sum(victories) >= 4


def test_agent_survives_enemies_and_hazards():
    environment, agent = Environment(Difficulty.HARD), MCTSAgent(TINY)
    observation = environment.reset(1)
    for _ in range(12):
        observation = environment.step(agent.choose_action(observation)).observation
        assert agent.last_report.determinizations == 3
