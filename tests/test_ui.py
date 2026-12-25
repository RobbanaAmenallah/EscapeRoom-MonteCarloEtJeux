"""Tests d'intégration de l'interface, exécutés sans ouvrir de fenêtre."""

import os
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

pygame = pytest.importorskip("pygame")

from escape_mind import Action, Difficulty, EventType, GameEvent, Position
from escape_mind.agents.decision_report import ActionStats, DecisionReport
from escape_mind.ui.app import App
from escape_mind.ui.controls import KEY_BINDINGS, action_from_event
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


def test_menu_changes_difficulty_and_disables_ai_mode(app):
    run_frames(app)
    press(app, pygame.K_DOWN)
    press(app, pygame.K_RIGHT)
    assert app.difficulty is Difficulty.MEDIUM
    ai_button = app.screen._buttons.buttons[3]
    assert not ai_button.enabled and "développement" in ai_button.note
    app.screen.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=ai_button.rect.center)
    )
    assert isinstance(app.screen, MenuScreen)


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


def test_every_event_type_can_be_described():
    for event_type in EventType:
        describe((GameEvent(event_type, Position(1, 1), 5, "cyan"),))
