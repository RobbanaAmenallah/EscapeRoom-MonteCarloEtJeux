"""Monte Carlo à plat et Information Set MCTS."""

from random import Random

import pytest

from conftest import DOWN, RIGHT, make_state
from escape_mind import Difficulty, Environment
from escape_mind.agents import AGENTS, SEARCH_AGENTS, MCTSAgent
from escape_mind.ai.config import MCTSConfig
from escape_mind.ai.flat_monte_carlo import FlatMonteCarlo
from escape_mind.ai.information_set import InformationSetMCTS, perceive
from escape_mind.ai.mcts import MCTS
from escape_mind.ai.world_view import WorldView
from escape_mind.core.transition import available_actions, simulate_transition

OPEN = """
#######
#S....#
#.###.#
#.....#
#.###.#
#....E#
#######
"""
#: Même carte, avec un piège caché à droite du départ.
TRAPPED = OPEN.replace("S.", "S^", 1)


def seen_from_start(state):
    return frozenset(WorldView(state, frozenset()).cells_in_sight(state))


def search_all(config, worlds, seed=1):
    engine = InformationSetMCTS(config)
    results = engine.search(
        worlds, available_actions(worlds[0]), Random(seed), seen_from_start(worlds[0])
    )
    return engine, results


def test_flat_search_spreads_the_budget_evenly_and_grows_no_tree():
    state = make_state(OPEN)
    config = MCTSConfig(iterations_per_world=41, search="flat")
    result = FlatMonteCarlo(config).search(state, available_actions(state), Random(1))
    visits = [stats.visits for stats in result.actions.values()]
    assert sum(visits) == result.iterations == 41 and max(visits) - min(visits) <= 1
    children = [c for edge in result.root.edges.values() for c in edge.children()]
    assert children and all(not child.edges for child in children)


def test_tree_search_goes_deeper_with_the_same_budget():
    state = make_state(OPEN)
    result = MCTS(MCTSConfig(iterations_per_world=41)).search(
        state, available_actions(state), Random(1)
    )
    assert any(child.edges for e in result.root.edges.values() for child in e.children())


def test_a_hidden_trap_is_not_perceived_before_it_triggers():
    safe, trapped = make_state(OPEN), make_state(TRAPPED)
    signatures = []
    for state in (safe, trapped):
        view = WorldView(state, seen_from_start(state))
        signatures.append(perceive(state, view, ()))
    assert signatures[0] == signatures[1]
    after = []
    for state in (safe, trapped):
        step = simulate_transition(state, RIGHT, Random(1))
        after.append(perceive(step.state, WorldView(state, frozenset()), step.events))
    assert after[0] != after[1]


def test_worlds_with_identical_observations_share_their_nodes():
    config = MCTSConfig(num_determinizations=2, iterations_per_world=30, search="information_set")
    engine, results = search_all(config, [make_state(OPEN), make_state(TRAPPED)])
    assert len(engine.root.edges[DOWN].children) == 1  # rien ne distingue les deux mondes
    assert len(engine.root.edges[RIGHT].children) == 2  # le piège se déclenche dans un seul
    assert engine.root.visits == sum(r.iterations for r in results) == 60


def test_every_action_is_first_tried_in_every_world():
    worlds = [make_state(OPEN), make_state(TRAPPED)]
    count = len(available_actions(worlds[0]))
    config = MCTSConfig(num_determinizations=2, iterations_per_world=count, search="information_set")
    _, results = search_all(config, worlds)
    assert all([s.visits for s in r.actions.values()] == [1] * count for r in results)


def test_the_shared_tree_never_modifies_the_worlds_and_is_reproducible():
    worlds = [make_state(OPEN), make_state(TRAPPED)]
    before = [world.copy() for world in worlds]
    config = MCTSConfig(num_determinizations=2, iterations_per_world=25, search="information_set")
    values = []
    for _ in range(2):
        _, results = search_all(config, worlds)
        values.append([{a: s.total_reward for a, s in r.actions.items()} for r in results])
    assert worlds == before and values[0] == values[1]


def test_node_limit_is_respected():
    config = MCTSConfig(
        num_determinizations=1, iterations_per_world=80, search="information_set",
        max_nodes_per_world=5,
    )
    engine, results = search_all(config, [make_state(OPEN)])
    assert engine.nodes == 5 and results[0].iterations == 80


@pytest.mark.parametrize("search", sorted(SEARCH_AGENTS.values()))
def test_every_simulation_is_reported_with_its_path(search):
    config = MCTSConfig(num_determinizations=4, iterations_per_world=8, search=search, seed=1)
    observation = Environment(Difficulty.EASY).reset(3)
    agent = MCTSAgent(config)
    assert agent.choose_action(observation) in observation.available_actions
    report = agent.last_report
    assert len(report.futures) == report.total_simulations == 32
    for future in report.futures:
        assert future.path[0] == observation.position
        assert all(a.manhattan(b) == 1 for a, b in zip(future.path, future.path[1:]))


@pytest.mark.parametrize("name", sorted(SEARCH_AGENTS))
def test_search_agents_are_registered(name):
    assert AGENTS[name](1).config.search == SEARCH_AGENTS[name]


def test_unknown_search_is_refused():
    with pytest.raises(ValueError):
        MCTSConfig(search="magique")
