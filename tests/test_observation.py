"""Tests de l'observabilité partielle : rien de caché ne doit jamais filtrer."""

from dataclasses import fields, is_dataclass
from enum import Enum
from random import Random

import pytest

from escape_mind import (
    Difficulty,
    Environment,
    GameState,
    Maze,
    Position,
    Terrain,
    Visibility,
)
from escape_mind.core.transition import available_actions
from escape_mind.entities import Enemy, HiddenObstacle, Key, Trap

from conftest import INSPECT, LEFT, RIGHT, make_env, make_state, play


def walk(value):
    """Parcourt récursivement tout ce qui est accessible depuis une observation."""
    yield value
    if isinstance(value, Enum):
        return
    if is_dataclass(value):
        for field in fields(value):
            yield from walk(getattr(value, field.name))
    elif isinstance(value, (tuple, list, set, frozenset)):
        for item in value:
            yield from walk(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk(key)
            yield from walk(item)


def random_playthrough(difficulty, seed, steps=60):
    """Donne (environnement, observation) à chaque tour d'une partie aléatoire."""
    environment, rng = Environment(difficulty), Random(seed)
    observation = environment.reset(seed)
    yield environment, observation
    for _ in range(steps):
        if observation.is_terminal:
            return
        observation = environment.step(rng.choice(observation.available_actions)).observation
        yield environment, observation


def test_initially_only_the_surroundings_are_known():
    observation = make_env("######### #S.....E# #########").get_observation()
    assert observation.tile_at(Position(1, 3)).visibility is Visibility.VISIBLE
    far = observation.tile_at(Position(1, 4))
    assert far.terrain is Terrain.UNKNOWN and far.visibility is Visibility.UNKNOWN
    assert observation.find_terrain(Terrain.EXIT) == ()


def test_walls_block_visibility():
    observation = make_env("####### #S#a.E# #.....# #######").get_observation()
    assert observation.tile_at(Position(1, 2)).terrain is Terrain.WALL
    assert observation.tile_at(Position(1, 3)).terrain is Terrain.UNKNOWN


def test_explored_cells_are_remembered():
    environment = make_env("######### #S.....E# #########")
    observation = play(environment, RIGHT, RIGHT, RIGHT).observation
    tile = observation.tile_at(Position(1, 1))
    assert tile.visibility is Visibility.REMEMBERED
    assert (tile.terrain, tile.visited, tile.last_seen_turn) == (Terrain.START, True, 2)


def test_remembered_objects_are_not_refreshed_secretly():
    environment = make_env("######### #S+....E# #########")
    bonus = environment.get_observation().tile_at(Position(1, 2)).entity
    play(environment, RIGHT)  # ramasse le bonus
    environment._state.entities[Position(1, 1)] = bonus
    assert play(environment, INSPECT).observation.tile_at(Position(1, 1)).entity == bonus
    play(environment, RIGHT, RIGHT, RIGHT)
    # Le monde réel change hors du champ de vision : la mémoire garde l'ancien aspect.
    del environment._state.entities[Position(1, 1)]
    tile = play(environment, INSPECT).observation.tile_at(Position(1, 1))
    assert tile.visibility is Visibility.REMEMBERED
    assert tile.entity == bonus


@pytest.mark.parametrize("seed", range(4))
def test_observation_never_contains_hidden_information(difficulty, seed):
    allowed = (int, float, str, bool, type(None), tuple, Enum)
    for environment, observation in random_playthrough(difficulty, seed):
        state = environment._state
        for value in walk(observation):
            assert is_dataclass(value) or isinstance(value, allowed), type(value)
            assert not isinstance(value, (GameState, Maze, Random, list, dict, set))
            if is_dataclass(value):
                assert value.__dataclass_params__.frozen
            if isinstance(value, (Trap, HiddenObstacle)):
                assert value.revealed
        for r, row in enumerate(observation.tiles):
            for c, tile in enumerate(row):
                if tile.visibility is Visibility.UNKNOWN:
                    assert tile.terrain is Terrain.UNKNOWN
                    assert tile.entity is None and not tile.visited and not tile.inspected
                else:
                    assert tile.terrain is state.maze.terrain[r][c]
        for seen in observation.enemies:
            assert seen.visible == (seen.last_seen_turn == observation.turn)


@pytest.mark.parametrize("seed", range(4))
def test_worlds_that_differ_only_by_hidden_elements_look_identical(difficulty, seed):
    """Retire du monde réel tout ce qui n'a pas été découvert : l'observation est inchangée."""
    for environment, observation in random_playthrough(difficulty, seed, steps=25):
        state = environment._state
        cleaned = state.copy()
        for position, entity in state.entities.items():
            tile = observation.tile_at(position)
            hidden = isinstance(entity, (Trap, HiddenObstacle)) and not entity.revealed
            if hidden or tile.visibility is Visibility.UNKNOWN:
                del cleaned.entities[position]
        cleaned.enemies = tuple(
            enemy for enemy in state.enemies
            if observation.tile_at(enemy.position).visibility is Visibility.VISIBLE
        )
        assert environment._memory.observe(cleaned, observation.events) == observation
        assert available_actions(cleaned) == observation.available_actions


def test_hidden_differences_do_not_leak_through_a_whole_step():
    """Mêmes actions dans deux mondes différents hors de vue : mêmes résultats publics."""
    plain = "########## #S.......# #.######.# #......E.# ##########"
    altered = "########## #S...^.O.# #.######+# #..a?..E.# ##########"
    first, second = make_env(plain), make_env(altered)
    assert first.get_observation() == second.get_observation()
    for action in (RIGHT, LEFT, RIGHT):
        assert play(first, action) == play(second, action)


def test_available_actions_do_not_reveal_hidden_elements():
    environment = make_env("##### #SO.# #^#.# #..E# #####")
    clean = make_env("##### #S..# #.#.# #..E# #####")
    assert environment.get_available_actions() == clean.get_available_actions()


@pytest.mark.parametrize("seed", range(3))
def test_available_actions_agree_between_observation_and_state(difficulty, seed):
    for environment, observation in random_playthrough(difficulty, seed):
        assert available_actions(environment._state) == observation.available_actions


def test_observation_is_a_frozen_snapshot():
    environment = make_env("######### #S.....E# #########")
    before = environment.get_observation()
    copy_of_tiles = before.tiles
    play(environment, RIGHT, RIGHT)
    assert before.position == Position(1, 1)
    assert before.tiles is copy_of_tiles
    with pytest.raises(AttributeError):
        before.energy = 1000
    with pytest.raises(TypeError):
        before.tiles[1][1] = None


def test_rules_are_public_but_contain_no_seed():
    observation = Environment(Difficulty.EASY).reset(987654321)
    assert not any(value == 987654321 for value in walk(observation))


def test_enemy_outside_the_field_of_view_is_absent():
    state = make_state("########## #S......E# ##########")
    state.enemies = (Enemy(0, Position(1, 7)),)
    assert Environment.from_scenario(state).reset(0).enemies == ()
