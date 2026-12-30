"""L'IA ne doit dépendre que de ce que le joueur peut observer."""

import ast
from pathlib import Path

import pytest
from conftest import DOWN, RIGHT, make_state

import escape_mind
from escape_mind import Difficulty, Environment, Observation, Position
from escape_mind.agents import AGENTS, HeuristicAgent, MCTSAgent, agent_seed
from escape_mind.ai.config import MCTSConfig
from escape_mind.entities import HiddenObstacle, Trap
from escape_mind.experiments import run_episode

SOURCES = Path(escape_mind.__file__).parent
SMALL = MCTSConfig(num_determinizations=4, iterations_per_world=12, seed=7)

#: Mêmes murs ; la partie droite, jamais vue au départ, est très différente.
WORLD_A = """
###########
#S..#.....#
#.#.#.###.#
#.#.....#.#
#.#####.#.#
#.......#E#
###########
"""
WORLD_B = """
###########
#S..#....E#
#.#.#.###.#
#.#...^.#.#
#.#####.###
#.....O.+.#
###########
"""
COUNTS = dict(
    num_doors=0, num_hidden_obstacles=1, num_energy_traps=1, num_probabilistic_traps=0,
    num_single_use_traps=0, num_hazard_zones=0, num_energy_bonuses=0, num_enemies=0,
    extra_passages=1,
)


def test_same_observations_give_same_decisions_whatever_is_hidden():
    environments = [Environment.from_scenario(make_state(t, **COUNTS)) for t in (WORLD_A, WORLD_B)]
    observations = [environment.reset(seed) for seed, environment in enumerate(environments)]
    agents = [MCTSAgent(SMALL) for _ in environments]
    assert environments[0]._state != environments[1]._state
    compared = 0
    while observations[0] == observations[1]:
        actions = [agent.choose_action(o) for agent, o in zip(agents, observations)]
        assert actions[0] is actions[1]
        assert agents[0].last_report.action_stats == agents[1].last_report.action_stats
        assert agents[0].last_report.simulated_paths == agents[1].last_report.simulated_paths
        compared += 1
        if compared == 12:
            break
        observations = [e.step(a).observation for e, a in zip(environments, actions)]
    assert compared >= 1


def test_moving_hidden_dangers_does_not_change_the_decision(difficulty):
    """Même observation, pièges et obstacles cachés retirés du monde réel."""
    environment = Environment(difficulty)
    observation = environment.reset(11)
    emptied = environment._state.copy()
    for position, entity in environment._state.entities.items():
        if isinstance(entity, (Trap, HiddenObstacle)):
            del emptied.entities[position]
    other = Environment.from_scenario(emptied).reset(99)
    assert other == observation and emptied != environment._state
    decisions = [MCTSAgent(SMALL).choose_action(o) for o in (observation, other)]
    assert decisions[0] is decisions[1]


def test_worlds_do_not_copy_the_real_maze(classic_difficulty):
    environment, agent = Environment(classic_difficulty), MCTSAgent(SMALL)
    agent.choose_action(environment.reset(5))
    assert agent._worlds and all(w.maze != environment._state.maze for w in agent._worlds)


def test_playing_does_not_disturb_the_real_game():
    environment = Environment(Difficulty.MEDIUM)
    observation = environment.reset(2)
    state, rng = environment._state.copy(), environment._rng.getstate()
    MCTSAgent(SMALL).choose_action(observation)
    assert environment._state == state and environment._rng.getstate() == rng
    assert environment.get_observation() == observation


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_agents_receive_observations_only(name):
    agent, received = AGENTS[name](1), []
    if name == "mcts":
        agent = MCTSAgent(SMALL)
    choose = agent.choose_action

    def spy(*arguments, **options):
        received.append((arguments, options))
        return choose(*arguments, **options)

    agent.choose_action = spy
    run_episode(Environment.from_scenario(make_state("#####\n#S.E#\n#####", **{
        **COUNTS, "num_hidden_obstacles": 0, "num_energy_traps": 0, "extra_passages": 0,
    })), agent, 0)
    assert received
    assert all(len(a) == 1 and type(a[0]) is Observation and not o for a, o in received)


def test_ai_code_never_touches_the_real_game():
    """Aucun import d'Environment ni du générateur complet, aucun attribut privé du moteur."""
    forbidden = {"Environment", "generate_state", "PlayerMemory", "reveal_seed"}
    files = [*(SOURCES / "ai").glob("*.py"), *(SOURCES / "agents").glob("*.py")]
    assert len(files) > 12
    for file in files:
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                assert not forbidden & {alias.name for alias in node.names}, file.name
                assert "pygame" not in ast.dump(node), file.name
            elif isinstance(node, ast.Attribute):
                assert node.attr not in {"_state", "_memory", "reveal_seed", "_seed"}, file.name


def test_the_maze_seed_is_not_given_to_the_agent():
    assert agent_seed(42) not in (None, 42) and agent_seed(42) == agent_seed(42)
    assert agent_seed(None) is None


def test_an_obstacle_hit_is_learned_only_afterwards():
    environment = Environment.from_scenario(
        make_state("#######\n#S.O.E#\n#.###.#\n#.....#\n#######", **{**COUNTS, "num_energy_traps": 0})
    )
    observation = environment.reset(0)
    assert observation.tile_at(Position(1, 3)).entity is None
    environment.step(RIGHT)
    observation = environment.step(RIGHT).observation
    assert observation.tile_at(Position(1, 3)).entity == HiddenObstacle(revealed=True)
    assert RIGHT not in observation.available_actions and DOWN not in observation.available_actions
    assert HeuristicAgent(0).choose_action(observation) in observation.available_actions
