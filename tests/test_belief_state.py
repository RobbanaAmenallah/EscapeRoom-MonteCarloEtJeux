"""Connaissances de l'agent : certaines, anciennes ou inconnues."""

from conftest import DOWN, INSPECT, LEFT, RIGHT, WAIT, make_env, play

from escape_mind import Environment, Position
from escape_mind.ai.belief_state import BeliefState, Certainty

CORRIDOR = """
#########
#S......#
#.#####.#
#.......#
#.#####.#
#......E#
#########
"""


def believe(environment, *actions):
    """Joue des actions en montrant chaque observation à l'agent."""
    belief = BeliefState()
    belief.update(environment.get_observation())
    for action in actions:
        belief.update(play(environment, action).observation)
    return belief


def test_known_and_unknown_cells_partition_the_grid():
    belief = believe(make_env(CORRIDOR))
    known, unknown = belief.get_known_cells(), belief.get_unknown_cells()
    assert Position(1, 1) in known and Position(5, 7) in unknown
    assert len(known) + len(unknown) == 7 * 9 and not set(known) & set(unknown)


def test_certain_information_is_kept_when_out_of_sight():
    belief = believe(make_env(CORRIDOR))
    before = {p: belief.observation.tile_at(p).terrain for p in belief.get_known_cells()}
    environment = make_env(CORRIDOR)
    belief = believe(environment, *[RIGHT] * 6)
    assert all(belief.observation.tile_at(p).terrain is terrain for p, terrain in before.items())


def test_explored_cell_is_not_considered_safe_until_inspected():
    environment = make_env(CORRIDOR)
    belief = believe(environment, RIGHT)
    assert belief.certainty(Position(1, 1)) is Certainty.CERTAIN  # départ
    assert belief.certainty(Position(1, 2)) is Certainty.MAY_HIDE_TRAP  # traversée
    assert belief.certainty(Position(1, 3)) is Certainty.MAY_HIDE_ANYTHING  # vue de loin
    assert belief.certainty(Position(5, 7)) is Certainty.UNKNOWN
    belief.update(play(environment, INSPECT).observation)
    assert belief.certainty(Position(1, 2)) is Certainty.CERTAIN
    assert belief.certainty(Position(1, 3)) is Certainty.CERTAIN


def test_silent_entries_count_only_harmless_crossings():
    environment = make_env("#######\n#S.^..#\n#####.#\n#####E#\n#######")
    belief = believe(environment, RIGHT, RIGHT, LEFT)
    assert belief.silent_entries[Position(1, 2)] == 2
    assert belief.silent_entries[Position(1, 3)] == 0  # le piège s'est déclenché
    assert belief.known_entities()[Position(1, 3)].revealed


def test_collected_items_are_remembered():
    environment = make_env("#######\n#S.a+.#\n#####A#\n#####E#\n#######")
    belief = believe(environment, RIGHT, RIGHT, RIGHT)
    assert belief.collected_keys == {"violet": Position(1, 3)}
    assert belief.bonuses_collected == 1
    assert belief.known_entities() == {Position(2, 5): belief.known_entities()[Position(2, 5)]}


def test_enemy_sighting_becomes_old_information():
    environment = make_env("#########\n#S.M#####\n#.#.#####\n#.#.....#\n#.#####.#\n#......E#\n#########",
                           num_enemies=1, enemy_vision=0)
    belief = believe(environment)
    seen = belief.enemy_sightings[0]
    assert seen.enemy.position == Position(1, 3) and seen.turn == 0
    for _ in range(4):
        belief.update(play(environment, DOWN).observation)
    assert belief.observation.turn == 4
    assert belief.enemy_sightings[0].turn < 4  # la dernière position connue est conservée


def test_receiving_the_same_observation_twice_changes_nothing():
    environment = make_env(CORRIDOR)
    belief = believe(environment, RIGHT)
    belief.update(environment.get_observation())
    assert belief.silent_entries[Position(1, 2)] == 1 and belief.history_is_complete


def test_missed_turns_are_flagged():
    environment = make_env(CORRIDOR)
    belief = BeliefState()
    belief.update(environment.get_observation())
    belief.update(play(environment, WAIT, WAIT).observation)
    assert not belief.history_is_complete


def test_reset_and_new_game_forget_everything():
    environment = make_env("#######\n#S+..E#\n#######", num_energy_bonuses=1)
    belief = believe(environment, RIGHT)
    assert belief.bonuses_collected == 1
    belief.update(Environment().reset(3))  # tour 0 : une autre partie a commencé
    assert belief.bonuses_collected == 0 and not belief.silent_entries
    belief.reset()
    assert belief.observation is None and not belief.events
