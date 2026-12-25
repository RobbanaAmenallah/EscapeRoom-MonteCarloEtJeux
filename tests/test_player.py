import pytest

from escape_mind import EventType, Position
from escape_mind.core.errors import InvalidActionError

from conftest import DOWN, INSPECT, LEFT, RIGHT, UP, WAIT, event_types, make_env, play

CORRIDOR = "####### #S...E# #######"


def test_valid_move_costs_one_energy_and_one_turn():
    result = play(make_env(CORRIDOR), RIGHT)
    observation = result.observation
    assert observation.position == Position(1, 2)
    assert (observation.energy, observation.turn, observation.moves) == (99, 1, 1)
    assert not result.info.blocked


@pytest.mark.parametrize("action", [UP, DOWN, LEFT])
def test_bumping_into_a_wall_costs_a_turn_without_moving(action):
    result = play(make_env(CORRIDOR), action)
    observation = result.observation
    assert observation.position == Position(1, 1)
    assert (observation.energy, observation.turn, observation.moves) == (99, 1, 0)
    assert event_types(result) == [EventType.BLOCKED_BY_WALL]
    assert result.info.blocked


def test_grid_edges_cannot_be_crossed():
    environment = make_env("S.E")
    assert UP not in environment.get_available_actions()
    for action in (UP, DOWN, LEFT):
        assert play(environment, action).observation.position == Position(0, 0)


@pytest.mark.parametrize("action", [WAIT, INSPECT])
def test_wait_and_inspect_cost_energy(action):
    observation = play(make_env(CORRIDOR, wait_cost=2, inspect_cost=2), action).observation
    assert (observation.energy, observation.turn, observation.moves) == (98, 1, 0)


@pytest.mark.parametrize("bad_action", ["move_up", 0, None])
def test_unknown_action_is_rejected_without_side_effect(bad_action):
    environment = make_env(CORRIDOR)
    before = environment.get_observation()
    with pytest.raises(InvalidActionError):
        environment.step(bad_action)
    assert environment.get_observation() == before


def test_key_is_collected_then_consumed_by_its_door():
    environment = make_env("####### #SaA.E# #######")
    result = play(environment, RIGHT)
    assert result.observation.keys == ("violet",)
    assert EventType.KEY_COLLECTED in event_types(result)
    assert result.observation.tile_at(Position(1, 2)).entity is None

    result = play(environment, RIGHT)
    assert result.observation.position == Position(1, 3)
    assert result.observation.keys == ()
    assert EventType.DOOR_OPENED in event_types(result)


def test_open_door_stays_open():
    environment = make_env("####### #SaA.E# #######")
    result = play(environment, RIGHT, RIGHT, LEFT, RIGHT)
    assert result.observation.position == Position(1, 3)
    assert result.observation.tile_at(Position(1, 3)).entity.is_open


@pytest.mark.parametrize("text", ["###### #SA.E# ######", "####### #SaB.E# #######"])
def test_door_is_blocked_without_the_matching_key(text):
    environment = make_env(text)
    if "a" in text:
        play(environment, RIGHT)
    assert RIGHT not in environment.get_available_actions()
    position = environment.get_observation().position
    result = play(environment, RIGHT)
    assert result.observation.position == position
    assert event_types(result) == [EventType.BLOCKED_BY_DOOR]


def test_bonus_restores_energy_up_to_the_maximum():
    environment = make_env("####### #S.+.E# #######", initial_energy=50, bonus_energy=20)
    assert play(environment, RIGHT, RIGHT).observation.energy == 50 - 1 + 20 - 1
    environment = make_env("####### #S.+.E# #######", bonus_energy=20)
    # 99 avant le bonus, plafonné à 100, puis coût du déplacement.
    assert play(environment, RIGHT, RIGHT).observation.energy == 99
