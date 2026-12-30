"""Mode « Trois portes » : plan connu, pièges inconnus, choix définitif."""

from collections import Counter
from random import Random

import pytest

from escape_mind import CONFIGS, Difficulty, Environment, EventType, find_inconsistencies
from escape_mind.agents import HeuristicAgent, MCTSAgent
from escape_mind.ai.belief_state import BeliefState
from escape_mind.ai.config import MCTSConfig
from escape_mind.ai.determinization import DeterminizationGenerator
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.enums import Terrain
from escape_mind.core.position import neighbours
from escape_mind.entities import Door, Key, Trap
from escape_mind.generation.maze_generator import _distances, generate_state
from escape_mind.generation.three_doors import DETOUR, LOCKED, SHORTCUT, route_cells

CONFIG = CONFIGS[Difficulty.THREE_DOORS]
SEEDS = range(40)


@pytest.fixture(scope="module")
def states():
    return [generate_state(CONFIG, seed) for seed in SEEDS]


def doors_of(state):
    return {e.key_id: p for p, e in state.entities.items() if isinstance(e, Door)}


def direction(origin, target):
    delta = (target.row - origin.row, target.col - origin.col)
    return next(action for action, move in MOVE_DELTAS.items() if move == delta)


def start_game(seed=1):
    environment = Environment(Difficulty.THREE_DOORS)
    return environment, environment.reset(seed), doors_of(environment._state)


def fetch_key(environment, observation):
    """Va chercher la clé puis revient au départ."""
    state = environment._state
    key = next(p for p, e in state.entities.items() if isinstance(e, Key))
    closed = doors_of(state).values()
    for target in (key, state.maze.start):
        distances = _distances(state.maze.walkable, target, closed)
        while observation.position != target:
            here = observation.position
            step = min(
                (p for p in neighbours(here) if p in distances), key=distances.__getitem__
            )
            observation = environment.step(direction(here, step)).observation
    return observation


def test_layout_offers_three_separate_routes(states):
    for state in states:
        maze, doors = state.maze, doors_of(state)
        assert set(doors) == {SHORTCUT, DETOUR, LOCKED}
        assert set(doors.values()) < set(neighbours(maze.start))
        routes = {
            c: route_cells(maze.walkable, maze.start, maze.exit, door) for c, door in doors.items()
        }
        assert not routes[SHORTCUT] & routes[DETOUR] and not routes[DETOUR] & routes[LOCKED]
        assert len(routes[SHORTCUT]) < min(len(routes[DETOUR]), len(routes[LOCKED]))
        for color, cells in routes.items():
            assert any(p in cells for p in neighbours(maze.exit))
            assert color != LOCKED or not any(isinstance(state.entities.get(p), Trap) for p in cells)


def test_most_traps_are_in_the_shortcut_but_not_all():
    counts = Counter()
    for seed in range(150):
        state = generate_state(CONFIG, seed)
        maze, doors = state.maze, doors_of(state)
        for color in (SHORTCUT, DETOUR):
            cells = route_cells(maze.walkable, maze.start, maze.exit, doors[color])
            counts[color] += sum(isinstance(state.entities.get(p), Trap) for p in cells)
    share = counts[SHORTCUT] / counts.total()
    assert counts.total() == 150 * 8 and abs(share - CONFIG.shortcut_risk) < 0.1


def test_the_plan_is_known_but_never_the_traps():
    _, observation, doors = start_game()
    tiles = [tile for row in observation.tiles for tile in row]
    assert all(tile.terrain is not Terrain.UNKNOWN for tile in tiles)
    entities = [tile.entity for tile in tiles if tile.entity is not None]
    assert Counter(map(type, entities)) == {Door: 3, Key: 1}


@pytest.mark.parametrize("chosen, others", [(SHORTCUT, {DETOUR, LOCKED}), (DETOUR, {SHORTCUT, LOCKED})])
def test_crossing_a_door_seals_the_others_for_good(chosen, others):
    environment, observation, doors = start_game()
    result = environment.step(direction(observation.position, doors[chosen]))
    sealed = {e.key_id for e in result.info.events if e.type is EventType.DOOR_SEALED}
    assert sealed == others
    for color, position in doors.items():
        door = result.observation.tile_at(position).entity  # le joueur le sait aussitôt
        assert door.is_open is (color == chosen) and door.sealed is (color != chosen)


def test_a_sealed_door_ignores_its_key():
    assert Door(LOCKED).can_open((LOCKED,))
    assert not Door(LOCKED).condemned().can_open((LOCKED,))


def test_locked_door_needs_the_key_then_opens():
    environment, observation, doors = start_game()
    to_locked = direction(observation.position, doors[LOCKED])
    assert to_locked not in observation.available_actions
    observation = fetch_key(environment, observation)
    assert observation.keys == (LOCKED,) and to_locked in observation.available_actions
    assert HeuristicAgent(0).choose_action(observation) is to_locked
    result = environment.step(to_locked)
    assert result.observation.position == doors[LOCKED] and result.observation.keys == ()


def test_heuristic_agent_always_takes_the_shortcut():
    for seed in range(5):
        _, observation, doors = start_game(seed)
        action = HeuristicAgent(0).choose_action(observation)
        assert action is direction(observation.position, doors[SHORTCUT])


@pytest.mark.parametrize("seed", range(4))
def test_imagined_worlds_only_differ_by_their_traps(seed):
    environment, observation, _ = start_game(seed)
    belief, agent = BeliefState(), HeuristicAgent(0)
    belief.update(observation)
    places = set()
    while not observation.is_terminal:
        worlds = DeterminizationGenerator().generate(belief, 5, Random(seed))
        assert len(worlds) == 5
        for world in worlds:
            assert world.maze == environment._state.maze
            assert find_inconsistencies(world, observation) == ()
            traps = {p: e.kind for p, e in world.entities.items() if isinstance(e, Trap)}
            assert len(traps) == 8
            places.add(frozenset(traps))
        observation = environment.step(agent.choose_action(observation)).observation
        belief.update(observation)
    assert len(places) > 5


def test_silent_crossing_excludes_traps_that_always_trigger():
    environment, observation, doors = start_game(3)
    belief, agent = BeliefState(), HeuristicAgent(0)
    belief.update(observation)
    for _ in range(4):
        observation = environment.step(agent.choose_action(observation)).observation
        belief.update(observation)
    for world in DeterminizationGenerator().generate(belief, 60, Random(1)):
        for position in belief.silent_entries:
            entity = world.entities.get(position)
            assert not isinstance(entity, Trap) or entity.revealed or entity.probability < 1


@pytest.mark.parametrize("search", ["tree", "flat", "information_set"])
def test_every_search_weighs_the_three_options(search):
    _, observation, _ = start_game(2)
    agent = MCTSAgent(MCTSConfig(num_determinizations=8, iterations_per_world=6, search=search, seed=1))
    agent.choose_action(observation)
    moves = {s.action for s in agent.last_report.action_stats} - {Action.INSPECT, Action.WAIT}
    assert len(moves) == 3  # raccourci, détour, aller chercher la clé
