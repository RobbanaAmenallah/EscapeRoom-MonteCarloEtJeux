"""Recherche MCTS dans de petits mondes dont les valeurs se calculent à la main."""

import time
from random import Random

import pytest
from conftest import INSPECT, LEFT, RIGHT, WAIT, make_state

from escape_mind import GameStatus, available_actions
from escape_mind.ai.config import PROFILES, MCTSConfig
from escape_mind.ai.mcts import MCTS

EXACT = MCTSConfig(rollout_epsilon=0.0, rollout_noise=0.0, exploration_constant=0.3)


def search(state, iterations, config=EXACT, seed=0, **options):
    return MCTS(config).search(state, available_actions(state), Random(seed), iterations, **options)


def walk(node):
    yield node
    for edge in node.edges.values():
        for child in edge.children():
            yield from walk(child)


def test_finds_the_winning_action_in_a_known_maze():
    state = make_state("#######\n#..S.E#\n#######", initial_energy=20, max_energy=20)
    result = search(state, 200)
    best = max(result.actions, key=lambda a: result.actions[a].mean_reward)
    assert best is RIGHT
    assert result.actions[RIGHT].visits > result.actions[LEFT].visits


def test_value_of_an_immediate_victory_is_exact():
    state = make_state("####\n#SE#\n####", initial_energy=10, max_energy=10)
    result = search(state, 60)
    # Un point d'énergie sur dix, pondéré par 0,5, puis la victoire.
    assert result.actions[RIGHT].mean_reward == pytest.approx(1 - 0.05)
    assert result.actions[RIGHT].victories == result.actions[RIGHT].visits


def test_every_action_is_expanded_before_any_is_repeated():
    state = make_state("#####\n#S.E#\n#####")
    actions = available_actions(state)
    result = search(state, len(actions))
    assert {a: s.visits for a, s in result.actions.items()} == {a: 1 for a in actions}


def test_backpropagation_is_consistent_along_the_tree():
    state = make_state("#######\n#S.?.E#\n#######", initial_energy=30, max_energy=30)
    result = search(state, 300)
    root = result.root
    assert root.visits == result.iterations == 300
    for node in walk(root):
        for edge in node.edges.values():
            children = edge.children()
            assert edge.visits == sum(child.visits for child in children)
            assert all(child.parent is node and child.action is edge.action for child in children)
        chosen = sum(edge.visits for edge in node.edges.values())
        # Un nœud interne a été visité une fois de plus : lors de sa création.
        assert node.visits == chosen + (0 if node is root or node.is_terminal else 1) or (
            node.is_terminal and chosen == 0
        )


def test_discounted_returns_are_future_rewards():
    """G = r + gamma * G' : une seule itération se vérifie à la main."""
    state = make_state("#####\n#S.E#\n#####", initial_energy=10, max_energy=10)
    result = MCTS(EXACT.with_changes(discount_factor=0.5)).search(state, (RIGHT,), Random(0), 1)
    child = result.root.edges[RIGHT].children()[0]
    assert child.total_reward == pytest.approx(1 - 0.05)
    assert result.root.total_reward == pytest.approx(-0.05 + 0.5 * 0.95)


def test_probabilistic_action_value_converges_to_its_expectation():
    # Le piège (une chance sur deux) est mortel ; sinon la sortie est à deux pas.
    state = make_state("#####\n#S?E#\n#####", initial_energy=10, max_energy=10)
    config = EXACT.with_changes(exploration_constant=0.1)
    result = MCTS(config).search(state, (RIGHT,), Random(1), 3000)
    survive, die = -0.05 + 0.99 * 0.95, -1.5
    assert result.actions[RIGHT].mean_reward == pytest.approx((survive + die) / 2, abs=0.08)
    edge = result.root.edges[RIGHT]
    assert len(edge.outcomes) == 2  # une branche par issue
    deaths = sum(c.visits for c in edge.children() if c.state.status is GameStatus.DEFEAT)
    assert deaths / edge.visits == pytest.approx(0.5, abs=0.06)


def test_terminal_nodes_are_never_expanded():
    result = search(make_state("####\n#SE#\n####"), 100)
    terminals = [node for node in walk(result.root) if node.is_terminal]
    assert terminals and all(not node.edges and not node.untried_actions for node in terminals)
    finished = terminals[0].state
    assert MCTS(EXACT).search(finished, (), Random(0), 10).iterations == 0


def test_root_actions_stay_available_despite_a_supposed_obstacle():
    state = make_state("#####\n#SO.#\n###E#\n#####")
    result = search(state, 50)
    assert RIGHT in result.actions  # l'obstacle est caché : l'agent doit pouvoir s'y heurter


def test_similar_outcomes_are_bounded_when_enemies_move():
    text = "#########\n#S......#\n#.#.#.#.#\n#.....M.#\n#.#.#.#.#\n#M.....E#\n#########"
    config = EXACT.with_changes(max_similar_outcomes=3)
    result = search(make_state(text), 300, config)
    groups = [g for n in walk(result.root) for e in n.edges.values() for g in e.outcomes.values()]
    assert max(len(group) for group in groups) == 3


def test_memory_limit_stops_the_growth_but_not_the_search():
    result = search(make_state("#####\n#S.E#\n#####"), 200, EXACT.with_changes(max_nodes_per_world=10))
    assert result.nodes <= 10 and result.iterations == 200
    assert sum(1 for _ in walk(result.root)) <= 10


def test_search_is_reproducible_and_leaves_the_state_untouched():
    state = make_state("#######\n#S.?.E#\n#.###.#\n#..^..#\n#######")
    before = state.copy()
    runs = [search(state, 100, MCTSConfig(), seed=5) for _ in range(2)]
    assert runs[0].actions == runs[1].actions
    assert state == before


def test_deadline_and_cancellation_stop_the_search():
    state = make_state("#######\n#S...E#\n#######")
    begin = time.perf_counter()
    result = search(state, 10**9, deadline=begin + 0.05)
    assert time.perf_counter() - begin < 1.0 and result.iterations > 0
    assert search(state, 100, should_stop=lambda: True).iterations == 0


def test_useless_actions_are_valued_below_progress():
    state = make_state("#######\n#S...E#\n#######", initial_energy=20, max_energy=20)
    result = search(state, 400)
    values = {action: stats.mean_reward for action, stats in result.actions.items()}
    assert values[RIGHT] > values[WAIT] and values[RIGHT] > values[INSPECT]


def test_config_rejects_absurd_values():
    for changes in (
        {"num_determinizations": 0}, {"discount_factor": 0.0}, {"rollout_policy": "magic"},
        {"aggregation": "max"}, {"time_budget_ms": 0}, {"exploration_constant": -1},
    ):
        with pytest.raises(ValueError):
            MCTSConfig(**changes)
    assert set(PROFILES) == {"rapide", "standard", "avance"}
