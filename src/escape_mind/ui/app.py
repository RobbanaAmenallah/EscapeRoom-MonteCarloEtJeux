"""Fenêtre, boucle principale et navigation entre les écrans."""

from typing import Protocol

import pygame

from escape_mind.agents import AGENTS
from escape_mind.config import CONFIGS, GameConfig
from escape_mind.core.enums import Difficulty
from escape_mind.ui.menu import MenuScreen
from escape_mind.ui.screens import GameScreen

WINDOW_SIZE = (1180, 760)
FRAMES_PER_SECOND = 60
AGENT_LABELS = {"random": "Agent aléatoire (test)", "mcts": "IA MCTS"}


class Screen(Protocol):
    def handle_event(self, event: pygame.event.Event) -> None: ...

    def update(self, dt: float) -> None: ...

    def draw(self, surface: pygame.Surface) -> None: ...


class App:
    def __init__(self, difficulty: Difficulty = Difficulty.EASY, dynamics: bool = True) -> None:
        pygame.init()
        pygame.display.set_caption("ESCAPE MIND")
        self._window = pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        self.difficulty = difficulty
        self._dynamics = dynamics
        self._agent_name: str | None = None
        self._game: GameScreen | None = None
        self._running = True
        self.screen: Screen = MenuScreen(self)

    def run(self) -> None:
        clock = pygame.time.Clock()
        while self._running:
            dt = min(0.1, clock.tick(FRAMES_PER_SECOND) / 1000)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit()
                else:
                    self.screen.handle_event(event)
            self.screen.update(dt)
            self.screen.draw(pygame.display.get_surface())
            pygame.display.flip()
        self._close_game()
        pygame.quit()

    # --- Navigation ----------------------------------------------------------

    def show(self, screen: Screen) -> None:
        self.screen = screen

    def show_menu(self) -> None:
        self._close_game()
        self.show(MenuScreen(self))

    def start_game(self, agent_name: str | None = None, seed: int | None = None) -> None:
        self._close_game()
        self._agent_name = agent_name
        agent = AGENTS[agent_name](seed) if agent_name else None
        label = AGENT_LABELS.get(agent_name, agent_name) if agent_name else ""
        self._game = GameScreen(self, self._config(), seed, agent, label)
        self.show(self._game)

    def restart_game(self) -> None:
        """Nouveau labyrinthe, avec la même difficulté et le même type de joueur."""
        self.start_game(self._agent_name)

    def quit(self) -> None:
        self._running = False

    def _config(self) -> GameConfig:
        config = CONFIGS[self.difficulty]
        return config if self._dynamics else config.without_dynamics()

    def _close_game(self) -> None:
        if self._game:
            self._game.close()
            self._game = None
