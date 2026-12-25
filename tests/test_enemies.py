from random import Random

from escape_mind import CONFIGS, Difficulty, EventType, Position, simulate_transition
from escape_mind.entities import HazardZone
from escape_mind.generation.maze_generator import generate_state

from conftest import RIGHT, WAIT, event_types, make_env, make_state, play


def test_enemy_chases_a_visible_player_then_is_stunned():
    environment = make_env("######## #S..M.E# ########", enemy_damage=10, enemy_cooldown=2)
    result = play(environment, WAIT, WAIT, WAIT)
    assert EventType.ENEMY_CONTACT in event_types(result)
    assert result.observation.energy == 100 - 3 - 10
    result = play(environment, WAIT, WAIT)  # deux tours d'étourdissement
    assert result.observation.energy == 85
    assert play(environment, WAIT).observation.energy == 74


def test_entering_an_enemy_cell_causes_a_single_contact():
    result = play(make_env("####### #SM..E# #######", enemy_damage=10), RIGHT)
    assert event_types(result).count(EventType.ENEMY_CONTACT) == 1
    assert result.observation.energy == 89


def test_enemies_never_cross_walls_locked_doors_obstacles_or_each_other():
    state = make_state("######### #S#M.MO.# #.#.#...# #.#A##.E# #.......# #########")
    rng = Random(4)
    for _ in range(150):
        state.player.energy = 100
        state.player.turns = 0
        state = simulate_transition(state, WAIT, rng).state
        positions = [enemy.position for enemy in state.enemies]
        assert len(set(positions)) == 2
        assert set(positions) <= {(1, 3), (1, 4), (1, 5), (2, 3), (2, 5), (2, 6), (2, 7),
                                  (1, 7), (3, 6), (3, 7), (4, 1), (4, 2), (4, 3), (4, 4),
                                  (4, 5), (4, 6), (4, 7), (3, 1), (2, 1), (1, 1)}


def test_memory_of_an_enemy_is_not_refreshed_secretly():
    environment = make_env("########### #M.S.....E# ###########", enemy_vision=0, enemy_damage=0)
    environment._rng.seed(0)
    observation = environment.get_observation()
    assert observation.enemies[0].visible
    spotted = {0: observation.enemies[0]}
    out_of_sight = 0
    for _ in range(5):
        observation = play(environment, RIGHT).observation
        for seen in observation.enemies:
            if seen.visible:
                assert seen.last_seen_turn == observation.turn
                spotted[0] = seen
            else:
                out_of_sight += 1
                assert seen.enemy == spotted[0].enemy
                assert seen.last_seen_turn == spotted[0].last_seen_turn < observation.turn
    assert out_of_sight > 0


def test_dynamics_can_be_disabled():
    state = generate_state(CONFIGS[Difficulty.HARD].without_dynamics(), 1)
    assert state.enemies == ()
    assert not any(isinstance(entity, HazardZone) for entity in state.entities.values())
