from collections import Counter
from dataclasses import replace

import pytest

from escape_mind import CONFIGS, Difficulty, Terrain, TrapKind
from escape_mind.core.errors import MazeGenerationError
from escape_mind.core.position import neighbours
from escape_mind.entities import (
    Door,
    EnergyBonus,
    HazardZone,
    HiddenObstacle,
    Key,
    Trap,
)
from escape_mind.generation.maze_generator import _distances, generate_state
from escape_mind.generation.maze_validator import find_cheapest_path, validate_state
from escape_mind.generation.scenario import REFERENCE_SCENARIO

from conftest import make_state

SEEDS = range(12)


@pytest.fixture(scope="module")
def worlds():
    return {d: [generate_state(CONFIGS[d], seed) for seed in SEEDS] for d in Difficulty}


def test_dimensions_start_and_exit(worlds, difficulty):
    config = CONFIGS[difficulty]
    for state in worlds[difficulty]:
        maze = state.maze
        assert (maze.rows, maze.cols) == (config.rows, config.cols)
        assert maze.start != maze.exit
        assert maze.terrain_at(maze.start) is Terrain.START
        assert maze.terrain_at(maze.exit) is Terrain.EXIT
        assert state.player.position == maze.start


def test_worlds_are_solvable_with_the_available_energy(worlds, difficulty):
    config = CONFIGS[difficulty]
    for state in worlds[difficulty]:
        report = validate_state(state)
        assert report.is_valid, report.errors
        assert report.minimal_cost <= config.max_path_cost_ratio * config.initial_energy


def test_entities_are_on_free_floor_with_exact_counts(worlds, classic_difficulty):
    config = CONFIGS[classic_difficulty]
    for state in worlds[classic_difficulty]:
        for position in state.entities:
            assert state.maze.terrain_at(position) is Terrain.FLOOR
        counts = Counter(type(entity) for entity in state.entities.values())
        traps = Counter(e.kind for e in state.entities.values() if isinstance(e, Trap))
        assert counts[Key] == counts[Door] == config.num_doors
        assert counts[HiddenObstacle] == config.num_hidden_obstacles
        assert counts[HazardZone] == config.num_hazard_zones
        assert counts[EnergyBonus] == config.num_energy_bonuses
        assert traps[TrapKind.ENERGY] == config.num_energy_traps
        assert traps[TrapKind.PROBABILISTIC] == config.num_probabilistic_traps
        assert traps[TrapKind.SINGLE_USE] == config.num_single_use_traps
        assert len(state.enemies) == config.num_enemies


def test_no_danger_next_to_the_start(worlds, difficulty):
    for state in worlds[difficulty]:
        for cell in (state.maze.start, *neighbours(state.maze.start)):
            assert not isinstance(state.entities.get(cell), (Trap, HazardZone, HiddenObstacle))


def test_each_key_is_reachable_before_its_door(worlds, classic_difficulty):
    for state in worlds[classic_difficulty]:
        keys = {e.key_id: p for p, e in state.entities.items() if isinstance(e, Key)}
        obstacles = [p for p, e in state.entities.items() if isinstance(e, HiddenObstacle)]
        doors = {p: e.key_id for p, e in state.entities.items() if isinstance(e, Door)}
        # Ouvre les portes une à une, uniquement avec des clés déjà accessibles.
        locked = dict(doors)
        while locked:
            reachable = _distances(state.maze.walkable, state.maze.start, [*obstacles, *locked])
            openable = [p for p, key_id in locked.items() if keys[key_id] in reachable]
            assert openable, "Une porte enferme sa propre clé."
            del locked[openable[0]]


def test_same_seed_gives_same_world_and_seeds_differ(worlds, difficulty):
    assert generate_state(CONFIGS[difficulty], 3) == worlds[difficulty][3]
    assert len({state.maze.terrain for state in worlds[difficulty]}) == len(SEEDS)


def test_reference_scenario_is_valid():
    assert validate_state(make_state(REFERENCE_SCENARIO)).is_valid


@pytest.mark.parametrize(
    "text",
    [
        "####### #S.#.E# #######",
        "####### #S.OE.# #######",
        "####### #S.AaE# #######",
        "######## #SaA.BE# ########",
    ],
    ids=["mur", "obstacle", "clé derrière sa porte", "clé manquante"],
)
def test_validator_detects_unreachable_exit(text):
    report = validate_state(make_state(text))
    assert not report.is_valid
    assert report.minimal_cost is None


def test_validator_counts_dangers_in_the_minimal_cost():
    cost, path = find_cheapest_path(make_state("###### #S^.E# ######", energy_trap_damage=8))
    assert (cost, len(path)) == (3 + 8, 4)


def test_validator_does_not_reuse_a_consumed_key():
    assert find_cheapest_path(make_state("######## #SaA.AE# ########")) is None
    assert find_cheapest_path(make_state("######### #SaAaA.E# #########")) is not None


def test_validator_rejects_a_path_that_costs_too_much():
    report = validate_state(make_state("####### #S^^.E# #######", initial_energy=15))
    assert not report.is_valid
    assert report.minimal_cost == 20


def test_impossible_configuration_raises_an_explicit_error():
    config = replace(CONFIGS[Difficulty.EASY], num_hidden_obstacles=80, max_generation_attempts=3)
    with pytest.raises(MazeGenerationError, match="3 tentatives"):
        generate_state(config, 0)


@pytest.mark.parametrize(
    "change", [{"rows": 10}, {"initial_energy": 0}, {"num_doors": 9}, {"vision_radius": 0}]
)
def test_invalid_configurations_are_rejected(change):
    with pytest.raises(ValueError):
        replace(CONFIGS[Difficulty.EASY], **change)
