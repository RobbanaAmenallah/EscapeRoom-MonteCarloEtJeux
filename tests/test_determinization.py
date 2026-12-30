"""Les mondes imaginés respectent toujours ce que l'agent sait."""

from collections import Counter
from dataclasses import replace
from random import Random

import pytest
from conftest import INSPECT, play

from escape_mind import (
    CONFIGS, Difficulty, Environment, Position, Terrain, TrapKind, find_inconsistencies,
)
from escape_mind.agents import HeuristicAgent
from escape_mind.ai.belief_state import BeliefState, Certainty
from escape_mind.ai.determinization import DeterminizationGenerator
from escape_mind.ai.sampler import WorldSampler
from escape_mind.entities import Door, EnergyBonus, HazardZone, HiddenObstacle, Key, Trap
from escape_mind.generation.maze_generator import MIN_ENEMY_DISTANCE
from escape_mind.generation.maze_validator import find_cheapest_path


def explore(difficulty, seed, turns, inspect_every=0):
    """Croyance obtenue après ``turns`` tours de l'agent heuristique."""
    environment, agent = Environment(difficulty), HeuristicAgent(0)
    observation = environment.reset(seed)
    belief = BeliefState()
    belief.update(observation)
    while observation.turn < turns and not observation.is_terminal:
        inspect = inspect_every and observation.turn % inspect_every == 0
        action = INSPECT if inspect else agent.choose_action(observation)
        observation = environment.step(action).observation
        belief.update(observation)
    return belief


def imagine(belief, count=5, seed=0):
    return DeterminizationGenerator().generate(belief, count, Random(seed))


SITUATIONS = [(seed, turns) for seed in (1, 2, 3) for turns in (0, 15, 40)]


@pytest.mark.parametrize("seed, turns", SITUATIONS)
def test_worlds_agree_with_every_observation(difficulty, seed, turns):
    belief = explore(difficulty, seed, turns, inspect_every=7)
    observation = belief.observation
    if observation.is_terminal:
        pytest.skip("partie déjà terminée")
    worlds = imagine(belief)
    assert len(worlds) == 5
    for world in worlds:
        assert find_inconsistencies(world, observation) == ()
        player = world.player
        assert (player.position, player.energy, player.keys, player.turns) == (
            observation.position, observation.energy, observation.keys, observation.turn
        )
        for position in belief.get_known_cells():  # murs et passages connus
            assert world.maze.terrain_at(position) is observation.tile_at(position).terrain
        for position, entity in belief.known_entities().items():  # pièges révélés, portes...
            assert world.entities[position] == entity


@pytest.mark.parametrize("seed, turns", SITUATIONS)
def test_worlds_respect_the_exact_public_quantities(classic_difficulty, seed, turns):
    belief = explore(classic_difficulty, seed, turns)
    rules = belief.observation.rules
    if belief.observation.is_terminal:
        pytest.skip("partie déjà terminée")
    for world in imagine(belief):
        count = Counter(type(entity) for entity in world.entities.values())
        traps = Counter(e.kind for e in world.entities.values() if isinstance(e, Trap))
        assert count[Door] == rules.num_doors
        assert count[HiddenObstacle] == rules.num_hidden_obstacles
        assert count[HazardZone] == rules.num_hazard_zones
        assert count[EnergyBonus] == rules.num_energy_bonuses - belief.bonuses_collected
        assert count[Key] == rules.num_doors - len(belief.collected_keys)
        assert traps[TrapKind.ENERGY] == rules.num_energy_traps
        assert traps[TrapKind.PROBABILISTIC] == rules.num_probabilistic_traps
        assert traps[TrapKind.SINGLE_USE] == rules.num_single_use_traps
        assert len(world.enemies) == rules.num_enemies


def test_initial_worlds_follow_the_generator_rules(classic_difficulty):
    belief = explore(classic_difficulty, 5, 0)
    rules = belief.observation.rules
    for world in imagine(belief, 10):
        cost, _ = find_cheapest_path(world)
        assert cost <= rules.initial_energy * rules.max_path_cost_ratio
        assert all(e.position.manhattan(world.maze.start) >= MIN_ENEMY_DISTANCE for e in world.enemies)
        for row in range(rules.rows):
            for col in range(rules.cols):
                if row % 2 == col % 2:  # salles praticables, piliers murés
                    assert (Position(row, col) in world.maze.walkable) is (row % 2 == 1)


def test_hidden_elements_are_never_put_on_cells_known_to_be_free():
    belief = explore(Difficulty.HARD, 4, 60, inspect_every=5)
    for world in imagine(belief, 10):
        for position, entity in world.entities.items():
            if entity == belief.known_entities().get(position):
                continue
            certainty = belief.certainty(position)
            assert certainty is not Certainty.CERTAIN
            if isinstance(entity, HiddenObstacle) or getattr(entity, "probability", 0) == 1.0:
                assert certainty is not Certainty.MAY_HIDE_TRAP
            if not isinstance(entity, (HiddenObstacle, Trap)):
                assert certainty is Certainty.UNKNOWN  # il serait visible


def test_silent_crossings_make_a_probabilistic_trap_less_likely():
    belief = explore(Difficulty.EASY, 1, 12)
    crossed, once = [
        p for p in belief.silent_entries if belief.certainty(p) is Certainty.MAY_HIDE_TRAP
    ][3:5]
    belief.silent_entries.update({crossed: 6})
    found = Counter()
    for world in imagine(belief, 500):
        for position, entity in world.entities.items():
            if isinstance(entity, Trap) and entity.kind is TrapKind.PROBABILISTIC:
                found[position] += 1
    assert found[crossed] < found[once]


def test_worlds_are_diverse_and_reproducible():
    belief = explore(Difficulty.MEDIUM, 2, 10)
    worlds = imagine(belief, 8, seed=3)
    assert len({world.maze for world in worlds}) == 8
    assert worlds == imagine(belief, 8, seed=3)
    assert worlds != imagine(belief, 8, seed=4)


def test_worlds_are_independent_objects():
    first, second = imagine(explore(Difficulty.EASY, 1, 5), 2)
    snapshot = second.copy()
    first.entities.clear()
    first.player.energy = 1
    assert second == snapshot


def test_worlds_where_the_player_can_no_longer_win_are_kept():
    belief = explore(Difficulty.EASY, 1, 5)
    belief.observation = replace(belief.observation, energy=2)
    worlds = imagine(belief)
    assert len(worlds) == 5
    assert all(find_cheapest_path(world)[0] > 2 for world in worlds)


def test_contradictory_observations_yield_diagnostics_not_worlds():
    belief = explore(Difficulty.EASY, 1, 5)
    rows = [list(row) for row in belief.observation.tiles]
    start = belief.observation.find_terrain(Terrain.START)[0]
    rows[start.row][start.col] = replace(rows[start.row][start.col], terrain=Terrain.FLOOR)
    belief.observation = replace(belief.observation, tiles=tuple(map(tuple, rows)))
    generator = DeterminizationGenerator()
    assert generator.generate(belief, 5, Random(0)) == []
    assert "départ" in " ".join(generator.diagnostics.messages())


def test_missing_worlds_are_reported_instead_of_invented():
    # Aucun trajet ne peut respecter ce budget : tous les candidats sont rejetés.
    rules = replace(CONFIGS[Difficulty.EASY], num_hidden_obstacles=60)
    belief = explore(Difficulty.EASY, 1, 0)
    belief.observation = replace(belief.observation, rules=rules)
    generator = DeterminizationGenerator(attempts_per_world=3)
    assert generator.generate(belief, 4, Random(0)) == []
    assert generator.diagnostics.attempts == 12 and generator.diagnostics.messages()


def test_generation_survives_missed_turns():
    environment, agent = Environment(Difficulty.EASY), HeuristicAgent(0)
    observation = environment.reset(1)
    while observation.turn < 25:
        observation = environment.step(agent.choose_action(observation)).observation
    belief = BeliefState()
    belief.update(observation)  # première observation reçue au tour 25
    assert not belief.history_is_complete
    worlds = imagine(belief)
    assert worlds and all(find_inconsistencies(w, observation) == () for w in worlds)


def test_kept_worlds_are_updated_or_refuted(difficulty):
    environment, agent = Environment(difficulty), HeuristicAgent(0)
    observation = environment.reset(6)
    belief, generator, rng = BeliefState(), DeterminizationGenerator(), Random(0)
    belief.update(observation)
    worlds, kept, refuted = generator.generate(belief, 5, rng), 0, 0
    for _ in range(8):
        belief.update(play(environment, agent.choose_action(belief.observation)).observation)
        survivors = generator.carry_over(worlds, belief, rng)
        for world in survivors:
            assert find_inconsistencies(world, belief.observation) == ()
            for position, entity in world.entities.items():
                if isinstance(entity, Trap) and entity.probability == 1.0 and not entity.revealed:
                    assert position not in belief.silent_entries
        kept, refuted = kept + len(survivors), refuted + len(worlds) - len(survivors)
        worlds = survivors + generator.generate(belief, 5 - len(survivors), rng)
    assert kept and refuted


def test_sampler_uses_the_position_of_a_known_key():
    """La clé d'une porte se trouve dans la région qui la précède."""
    belief = explore(Difficulty.MEDIUM, 3, 60)
    if not belief.collected_keys:
        pytest.skip("aucune clé ramassée")
    world, initial = WorldSampler(belief).sample(Random(1), strict=False)
    assert find_cheapest_path(initial) is not None
    for color, position in belief.collected_keys.items():
        assert initial.entities[position] == Key(color)
