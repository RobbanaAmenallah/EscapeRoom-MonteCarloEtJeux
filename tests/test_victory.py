import pytest

from escape_mind import DefeatCause, EventType, GameStatus
from escape_mind.core.errors import EscapeMindError, GameOverError

from conftest import RIGHT, WAIT, event_types, make_env, play


def test_victory_requires_reaching_the_exit_with_energy():
    environment = make_env("#### #SE# ####")
    result = play(environment, RIGHT)
    assert result.terminated and not result.truncated
    assert result.observation.status is GameStatus.VICTORY
    assert result.observation.defeat_cause is None
    assert result.observation.available_actions == ()
    assert result.reward == pytest.approx(1.0 - 0.5 / 100)


def test_reaching_the_exit_with_no_energy_left_is_a_defeat():
    result = play(make_env("#### #SE# ####", initial_energy=1), RIGHT)
    assert result.observation.status is GameStatus.DEFEAT
    assert result.observation.energy == 0


@pytest.mark.parametrize(
    ("text", "action", "energy", "cause"),
    [
        ("##### #S.E# #####", WAIT, 1, DefeatCause.EXHAUSTION),
        ("##### #S^E# #####", RIGHT, 5, DefeatCause.TRAP),
        ("##### #S~E# #####", RIGHT, 5, DefeatCause.HAZARD),
        ("##### #SME# #####", RIGHT, 5, DefeatCause.ENEMY),
    ],
)
def test_defeat_when_energy_reaches_zero(text, action, energy, cause):
    result = play(make_env(text, initial_energy=energy), action)
    assert result.terminated and not result.truncated
    assert result.observation.status is GameStatus.DEFEAT
    assert result.observation.defeat_cause is cause
    assert result.observation.energy == 0
    assert result.reward < -1.0
    assert EventType.DEFEAT in event_types(result)


def test_turn_limit_truncates_the_game():
    environment = make_env("##### #S.E# #####", max_turns=3)
    assert not play(environment, WAIT, WAIT).truncated
    result = play(environment, WAIT)
    assert result.truncated and not result.terminated
    assert environment.is_terminal() and environment.is_truncated()
    assert result.observation.defeat_cause is DefeatCause.TURN_LIMIT


def test_no_action_after_the_end_without_reset():
    environment = make_env("#### #SE# ####")
    final = play(environment, RIGHT).observation
    with pytest.raises(GameOverError):
        environment.step(WAIT)
    assert environment.get_observation() == final
    assert environment.reset().status is GameStatus.RUNNING
    assert not environment.is_terminal()


def test_seed_is_revealed_only_after_the_end():
    environment = make_env("#### #SE# ####", seed=42)
    with pytest.raises(EscapeMindError):
        environment.reveal_seed()
    play(environment, RIGHT)
    assert environment.reveal_seed() == 42
