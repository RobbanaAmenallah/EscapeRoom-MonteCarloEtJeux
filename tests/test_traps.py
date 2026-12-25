from random import Random

from escape_mind import EventType, Position, simulate_transition
from escape_mind.entities import HazardZone, Trap

from conftest import INSPECT, LEFT, RIGHT, WAIT, event_types, make_env, make_state, play


def test_energy_trap_triggers_at_each_entry():
    environment = make_env("####### #S^..E# #######", energy_trap_damage=8)
    result = play(environment, RIGHT)
    assert result.observation.energy == 100 - 8 - 1
    assert EventType.TRAP_TRIGGERED in event_types(result)
    assert result.observation.tile_at(Position(1, 2)).entity.revealed
    result = play(environment, LEFT, RIGHT)
    assert result.observation.traps_triggered == 2


def test_single_use_trap_is_disarmed_after_triggering():
    environment = make_env("####### #S!..E# #######", single_use_trap_damage=15)
    assert play(environment, RIGHT).observation.energy == 84
    result = play(environment, LEFT, RIGHT)
    assert result.observation.energy == 82
    assert result.observation.traps_triggered == 1
    trap = result.observation.tile_at(Position(1, 2)).entity
    assert trap.revealed and not trap.active


def test_waiting_on_a_trap_does_not_trigger_it_again():
    result = play(make_env("####### #S^..E# #######"), RIGHT, WAIT)
    assert result.observation.traps_triggered == 1


def test_probabilistic_trap_follows_the_injected_generator():
    state = make_state("####### #S?..E# #######", probabilistic_trap_chance=0.5)
    for seed in range(30):
        expected = Random(seed).random() < 0.5
        result = simulate_transition(state, RIGHT, Random(seed))
        assert (result.state.player.traps_triggered == 1) is expected


def test_probabilistic_trap_that_fails_stays_hidden_and_silent():
    text = "####### #S?..E# #######"
    result = play(make_env(text, probabilistic_trap_chance=0.0), RIGHT)
    safe = play(make_env(text.replace("?", "."), probabilistic_trap_chance=0.0), RIGHT)
    assert event_types(result) == [EventType.MOVED]
    assert result == safe


def test_hidden_obstacle_is_revealed_by_a_blocked_attempt():
    environment = make_env("####### #S.O.E# #.....# #######")
    observation = play(environment, RIGHT).observation
    assert observation.tile_at(Position(1, 3)).entity is None
    assert RIGHT in observation.available_actions

    result = play(environment, RIGHT)
    assert result.observation.position == Position(1, 2)
    assert (result.observation.energy, result.observation.turn) == (98, 2)
    assert event_types(result) == [EventType.OBSTACLE_REVEALED, EventType.BLOCKED_BY_OBSTACLE]
    assert result.observation.tile_at(Position(1, 3)).entity.revealed
    assert RIGHT not in result.observation.available_actions


def test_inspection_reveals_only_nearby_secrets_in_sight():
    environment = make_env("####### #S^^.E# #O##### #.....# #######")
    result = play(environment, INSPECT)
    observation = result.observation
    assert isinstance(observation.tile_at(Position(1, 2)).entity, Trap)
    assert observation.tile_at(Position(2, 1)).entity.revealed
    assert observation.tile_at(Position(1, 3)).entity is None  # visible, mais trop loin
    assert observation.tile_at(Position(1, 2)).inspected
    assert not observation.tile_at(Position(1, 3)).inspected
    assert observation.energy == 99  # inspecter ne déclenche rien


def test_inspection_does_not_see_through_a_wall():
    environment = make_env("##### #S#.# #.#^# #...# ###E#")
    result = play(environment, INSPECT)
    assert EventType.TRAP_REVEALED not in event_types(result)


def test_hazard_zone_depends_only_on_the_turn_number():
    zone = HazardZone(damage=6, period=6, active_turns=3, phase=0)
    assert [zone.is_active(turn) for turn in range(7)] == [True] * 3 + [False] * 3 + [True]

    environment = make_env("####### #S~..E# #######", hazard_damage=6)
    assert play(environment, RIGHT).observation.energy == 93  # tour 1 : active
    assert play(environment, WAIT).observation.energy == 86  # tour 2 : active
    assert play(environment, WAIT).observation.energy == 85  # tour 3 : inactive
