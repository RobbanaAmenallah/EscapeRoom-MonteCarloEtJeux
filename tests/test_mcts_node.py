"""Statistiques des nœuds et formule UCT, vérifiées à la main."""

from math import log, sqrt

import pytest
from conftest import DOWN, LEFT, RIGHT, make_state

from escape_mind.ai.config import RewardConfig
from escape_mind.ai.mcts_node import ActionEdge, MCTSNode

REWARD = RewardConfig()
STATE = make_state("#####\n#S.E#\n#####")


def node_with(visits, *edges):
    return MCTSNode(STATE, edges={edge.action: edge for edge in edges}, visits=visits)


def test_mean_reward_is_total_over_visits():
    assert ActionEdge(LEFT, visits=4, total_reward=6.0).mean_reward == 1.5
    assert MCTSNode(STATE, visits=2, total_reward=-1.0).mean_reward == -0.5


def test_mean_without_visit_is_an_error_not_zero():
    with pytest.raises(ValueError):
        ActionEdge(LEFT).mean_reward
    with pytest.raises(ValueError):
        MCTSNode(STATE).mean_reward


def test_normalization_maps_extreme_returns_to_zero_and_one():
    assert REWARD.normalize(-1.5) == 0.0 and REWARD.normalize(1.5) == 1.0


def test_uct_selects_the_action_given_by_the_formula():
    often, rarely = ActionEdge(LEFT, 90, 90 * 0.6), ActionEdge(RIGHT, 10, 10 * 0.3)

    def uct(edge, c):
        return (edge.mean_reward + 1.5) / 3 + c * sqrt(log(100) / edge.visits)

    assert uct(often, 0.1) > uct(rarely, 0.1) and uct(often, 1.4) < uct(rarely, 1.4)
    node = node_with(100, often, rarely)
    assert node.select_edge(0.1, REWARD) is often  # exploitation
    assert node.select_edge(1.4, REWARD) is rarely  # exploration
    assert node.select_edge(0.0, REWARD) is often


def test_unvisited_action_has_priority_and_never_divides_by_zero():
    unvisited = ActionEdge(DOWN)
    assert node_with(5, ActionEdge(LEFT, 5, 7.0), unvisited).select_edge(1.4, REWARD) is unvisited
    assert node_with(0, ActionEdge(LEFT, 1, 0.0)).select_edge(1.4, REWARD).action is LEFT


def test_ties_are_broken_by_insertion_order():
    first, second = ActionEdge(RIGHT, 3, 1.0), ActionEdge(LEFT, 3, 1.0)
    assert node_with(6, first, second).select_edge(1.4, REWARD) is first
    assert node_with(6, second, first).select_edge(1.4, REWARD) is second


def test_node_without_action_cannot_select():
    with pytest.raises(ValueError):
        node_with(1).select_edge(1.4, REWARD)
