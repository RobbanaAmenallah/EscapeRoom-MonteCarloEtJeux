"""Tests d'intégration de l'interface, exécutés sans ouvrir de fenêtre."""

import os
import time
from dataclasses import replace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

pygame = pytest.importorskip("pygame")

from escape_mind import (
    Action, Difficulty, Environment, EventType, GameEvent, GameStatus, Position,
)
from escape_mind.agents import MCTSAgent
from escape_mind.agents.decision_report import ActionStats, DecisionReport, SimulatedFuture
from escape_mind.ui import theme
from escape_mind.ui.ai_overlay import gather_futures, outlook_color
from escape_mind.ui.app import App
from escape_mind.ui.controls import KEY_BINDINGS, action_from_event
from escape_mind.ui.duel import ComparisonScreen, DuelResult
from escape_mind.ui.menu import HelpScreen, MenuScreen
from escape_mind.ui.messages import describe
from escape_mind.ui.screens import GameScreen


@pytest.fixture
def app():
    application = App(Difficulty.EASY)
    yield application
    application.show_menu()  # arrête un éventuel agent


def press(app, key):
    app.screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def run_frames(app, count=1, dt=1 / 60):
    for _ in range(count):
        app.screen.update(dt)
        app.screen.draw(pygame.display.get_surface())


def lose(app):
    while not app.screen._observation.is_terminal:
        press(app, pygame.K_SPACE)
    run_frames(app, 60)


def test_frames_never_advance_the_game(app):
    app.start_game(seed=1)
    before = app.screen._observation
    run_frames(app, 120)
    assert app.screen._observation is before


def test_one_key_press_plays_exactly_one_turn(app):
    app.start_game(seed=1)
    for expected, key in enumerate((pygame.K_e, pygame.K_SPACE, pygame.K_z, pygame.K_LEFT), 1):
        press(app, key)
        run_frames(app, 3)
        assert app.screen._observation.turn == expected
    press(app, pygame.K_p)
    assert app.screen._observation.turn == 4


def test_azerty_qwerty_and_arrow_bindings():
    groups = {
        Action.MOVE_UP: (pygame.K_UP, pygame.K_z, pygame.K_w),
        Action.MOVE_LEFT: (pygame.K_LEFT, pygame.K_q, pygame.K_a),
        Action.MOVE_DOWN: (pygame.K_DOWN, pygame.K_s),
        Action.MOVE_RIGHT: (pygame.K_RIGHT, pygame.K_d),
    }
    for action, keys in groups.items():
        assert all(KEY_BINDINGS[key] is action for key in keys)
    assert action_from_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_e)) is None


def test_pause_blocks_actions(app):
    app.start_game(seed=1)
    game = app.screen
    press(app, pygame.K_ESCAPE)
    run_frames(app)
    press(app, pygame.K_e)
    assert game._observation.turn == 0
    press(app, pygame.K_ESCAPE)
    press(app, pygame.K_e)
    assert game._observation.turn == 1


def test_pause_button_is_clickable(app):
    app.start_game(seed=1)
    run_frames(app)
    center = app.screen._hud.pause_button.center
    app.screen.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=center))
    assert app.screen._paused


def test_help_opened_from_pause_returns_to_the_same_game(app):
    app.start_game(seed=1)
    game = app.screen
    press(app, pygame.K_ESCAPE)
    press(app, pygame.K_DOWN)
    press(app, pygame.K_RETURN)
    assert isinstance(app.screen, HelpScreen)
    run_frames(app)
    press(app, pygame.K_ESCAPE)
    assert app.screen is game


def test_end_screen_then_replay_and_menu(app):
    app.start_game(seed=1)
    first = app.screen
    lose(app)
    assert first._show_end
    press(app, pygame.K_RETURN)  # Rejouer
    assert isinstance(app.screen, GameScreen) and app.screen is not first
    assert app.screen._observation.turn == 0
    lose(app)
    press(app, pygame.K_RIGHT)
    press(app, pygame.K_RETURN)  # Retour au menu
    assert isinstance(app.screen, MenuScreen)


def click(app, label):
    run_frames(app)
    button = next(b for b in app.screen._buttons.buttons if b.label.startswith(label))
    app.screen.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=button.rect.center)
    )


def wait_until(app, condition, seconds=20):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        run_frames(app, dt=0.2)
        time.sleep(0.002)
    assert condition()


def test_menu_changes_difficulty_and_ai_profile(app):
    run_frames(app)
    press(app, pygame.K_DOWN)
    press(app, pygame.K_RIGHT)
    assert app.difficulty is Difficulty.MEDIUM
    assert app.ai_profile == "rapide"
    click(app, "Profil de l'IA")  # moitié droite : profil suivant
    assert app.ai_profile == "standard"


@pytest.mark.parametrize("label, player, advisor", [
    ("Nouvelle partie", None, None), ("Mode IA", MCTSAgent, None),
    ("IA assistée", None, MCTSAgent), ("Humain contre IA", None, None),
])
def test_every_mode_starts_from_the_menu(app, label, player, advisor):
    click(app, label)
    assert isinstance(app.screen, GameScreen)
    assert type(app.screen._agent) is (player or type(None))
    assert type(app.screen._advisor) is (advisor or type(None))


def test_mcts_agent_plays_and_its_report_is_displayed(app):
    app.start_game("mcts", seed=1)
    wait_until(app, lambda: app.screen._observation.turn >= 3)
    report = app.screen._overlay.report
    assert report.total_simulations > 0 and report.determinizations > 0
    run_frames(app)
    press(app, pygame.K_TAB)
    assert not app.screen._overlay.visible
    run_frames(app)


def test_abandoned_game_is_no_longer_controlled(app):
    app.start_game("mcts", seed=1)
    run_frames(app, 2)
    old = app.screen
    app.restart_game()
    assert app.screen is not old and app.screen._agent is not old._agent
    turn = old._observation.turn
    wait_until(app, lambda: app.screen._observation.turn >= 1)
    assert old._observation.turn == turn and old._decision is None


def test_assisted_mode_recommends_without_playing(app):
    app.start_assisted_game(seed=1)
    game = app.screen
    run_frames(app)
    assert game._overlay.report is None
    press(app, pygame.K_h)
    wait_until(app, lambda: game._overlay.report is not None)
    assert game._observation.turn == 0  # conseiller n'est pas jouer
    assert game._overlay.report.chosen_action in game._observation.available_actions
    run_frames(app)
    press(app, pygame.K_e)
    assert game._observation.turn == 1 and game._overlay.report is None


def test_advice_on_a_past_situation_is_ignored(app):
    app.start_assisted_game(seed=1)
    game = app.screen
    press(app, pygame.K_h)
    press(app, pygame.K_e)  # le joueur agit pendant la réflexion
    game._executor.submit(lambda: None).result(timeout=20)
    run_frames(app, 3)
    assert game._overlay.report is None and game._decision is None
    assert game._advisor.belief.observation.turn == 1
    assert game._advisor.belief.history_is_complete


def test_duel_plays_the_same_maze_then_compares(app):
    app.start_duel(seed=1)
    human = app.screen
    start = human._observation
    lose(app)
    press(app, pygame.K_RETURN)  # Au tour de l'IA
    ai = app.screen
    assert isinstance(ai._agent, MCTSAgent) and ai._observation == start
    assert ai._agent.belief.observation in (None, start)  # aucune connaissance préalable
    ai._end_buttons.buttons[0].on_click()
    assert isinstance(app.screen, ComparisonScreen)
    run_frames(app)
    labels = [row[0] for row in app.screen._result.rows()]
    assert labels[0] == "Résultat" and "Pièges déclenchés" in labels
    click(app, "Nouveau duel")
    assert isinstance(app.screen, GameScreen)


def test_agent_plays_through_the_interface_and_ignores_the_keyboard(app):
    app.start_game("random", seed=1)
    press(app, pygame.K_e)
    assert app.screen._observation.turn == 0
    deadline = time.monotonic() + 10
    while app.screen._observation.turn < 3 and time.monotonic() < deadline:
        run_frames(app, dt=0.2)
        time.sleep(0.005)
    assert app.screen._observation.turn >= 3
    assert app.screen._overlay.report is None  # aucune fausse statistique


@pytest.mark.parametrize("size", [(320, 240), (800, 560), (1920, 1080)])
def test_every_screen_supports_resizing(app, size):
    pygame.display.set_mode(size, pygame.RESIZABLE)
    run_frames(app)
    app.show(HelpScreen(app, app.show_menu))
    run_frames(app)
    app.difficulty = Difficulty.HARD
    app.start_game(seed=2)
    run_frames(app, 2)
    press(app, pygame.K_ESCAPE)
    run_frames(app)


def test_overlay_draws_only_when_a_report_exists(app):
    app.start_game(seed=1)
    run_frames(app)
    overlay, renderer = app.screen._overlay, app.screen._renderer
    surface = pygame.Surface((900, 700))
    empty = pygame.image.tobytes(surface, "RGB")
    overlay.draw(surface, renderer, 1.0)
    assert pygame.image.tobytes(surface, "RGB") == empty
    overlay.report = DecisionReport(
        Action.WAIT, (ActionStats(Action.WAIT, 1, 0.0, 0.0),), 1, ((Position(1, 1), Position(1, 2)),)
    )
    overlay.draw(surface, renderer, 1.0)
    assert pygame.image.tobytes(surface, "RGB") != empty


def test_duel_verdict():
    observation = Environment(Difficulty.EASY).reset(1)
    won = replace(observation, status=GameStatus.VICTORY, energy=10)
    lost = replace(observation, status=GameStatus.DEFEAT, energy=0)
    assert DuelResult(won, lost).verdict() == "Vous l'emportez !"
    assert DuelResult(won, replace(won, energy=20)).verdict() == "L'IA l'emporte"
    assert DuelResult(lost, lost).verdict() == "Égalité"


def test_colors_follow_the_simulated_success_rate():
    colors = [outlook_color(ActionStats(Action.WAIT, 1, rate, 0.0)) for rate in (0.9, 0.45, 0.1)]
    assert colors == [theme.GREEN, theme.ORANGE, theme.RED]


def test_every_event_type_can_be_described():
    for event_type in EventType:
        describe((GameEvent(event_type, Position(1, 1), 5, "cyan"),))


def test_futures_of_every_action_are_displayed_and_can_be_filtered(app):
    app.start_game("mcts", seed=1)
    game = app.screen
    wait_until(app, lambda: game._overlay.report is not None)
    report, overlay = game._overlay.report, game._overlay
    maps = gather_futures(report)
    assert set(maps) == {stats.action for stats in report.action_stats}
    assert {a: m.count for a, m in maps.items()} == {
        s.action: s.simulations for s in report.action_stats
    }
    images, focuses = set(), []
    for _ in range(len(maps) + 1):
        surface = pygame.Surface((900, 700))
        overlay.draw(surface, game._renderer, 1.0)
        images.add(pygame.image.tobytes(surface, "RGB"))
        focuses.append(overlay.focus)
        press(app, pygame.K_f)
    assert focuses[0] is None and set(focuses[1:]) == set(maps) and overlay.focus is None
    assert len(images) == len(maps) + 1


def test_a_repeated_passage_counts_once_per_simulation():
    a, b = Position(1, 1), Position(1, 2)
    futures = (
        SimulatedFuture(Action.MOVE_RIGHT, (a, b, a, b), GameStatus.VICTORY),
        SimulatedFuture(Action.MOVE_RIGHT, (a, b), GameStatus.DEFEAT),
    )
    future = gather_futures(DecisionReport(Action.MOVE_RIGHT, (), 1, futures=futures))[Action.MOVE_RIGHT]
    assert future.count == 2 and future.passages == {(a, b): 2}
    assert future.victories == {b: 1} and future.defeats == {b: 1}


def select_mode(app, label):
    button = app.screen._difficulty_button
    for _ in range(6):
        if label in button.label:
            return
        button.on_change(1)
    raise AssertionError(label)


def test_adaptive_level_follows_the_player_results(app):
    select_mode(app, "Adaptative")
    app.progression.level = app.difficulty = Difficulty.MEDIUM
    app.start_game()
    lose(app)
    assert "moyen" in app.screen._end_note
    press(app, pygame.K_RETURN)
    assert app.screen._observation.rules.name == "Moyen"
    lose(app)
    assert "Deux défaites" in app.screen._end_note
    press(app, pygame.K_RETURN)
    assert app.screen._observation.rules.name == "Facile"


def test_games_played_by_the_ai_do_not_change_the_adaptive_level(app):
    select_mode(app, "Adaptative")
    app.start_game("random")
    assert app.screen._on_end is None


def test_three_doors_mode_is_playable_from_the_menu(app):
    select_mode(app, "Trois portes")
    assert app.progression is None
    click(app, "Nouvelle partie")
    assert app.screen._observation.rules.three_doors
    run_frames(app, 3)
    lose(app)
    run_frames(app)
