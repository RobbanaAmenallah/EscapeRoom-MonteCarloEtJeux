"""Fenêtre, boucle principale et navigation entre les écrans."""

import secrets
from collections.abc import Callable
from typing import Protocol

import pygame

from escape_mind.agents import AGENTS, SEARCH_AGENTS, BaseAgent, agent_seed, make_mcts_agent
from escape_mind.ai.config import PROFILES
from escape_mind.config import CONFIGS, GameConfig
from escape_mind.core.enums import LEVELS, Difficulty
from escape_mind.core.observation import Observation
from escape_mind.progression import AdaptiveDifficulty
from escape_mind.ui.duel import ComparisonScreen, DuelResult
from escape_mind.ui.menu import MenuScreen
from escape_mind.ui.screens import GameScreen

WINDOW_SIZE = (1180, 760)
FRAMES_PER_SECOND = 60
AGENT_LABELS = {
    "random": "Agent aléatoire", "heuristic": "Agent heuristique", "mcts": "IA MCTS",
    "flat": "Monte Carlo à plat", "ismcts": "IA ISMCTS",
}
#: Temps de réflexion maximal par tour dans l'interface, quel que soit le profil.
THINKING_TIME_MS = {"rapide": 700, "standard": 2000, "avance": 6000}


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
        #: Progression en cours, ou ``None`` si le niveau est choisi à la main.
        self.progression: AdaptiveDifficulty | None = None
        self._dynamics = dynamics
        self.ai_profile = next(iter(PROFILES))
        self._restart: Callable[[], None] = self.start_game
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
        """Partie jouée par un humain, ou par un agent si ``agent_name`` est donné."""
        agent = self._make_agent(agent_name, seed) if agent_name else None
        label = AGENT_LABELS.get(agent_name, agent_name) if agent_name else ""
        on_end = None
        if self.progression and agent is None:  # seules les parties jouées sans aide comptent
            label, on_end = "Niveau adaptatif", self._record_result
        self._open_game(GameScreen(self, self._config(), seed, agent, label, on_end=on_end))
        self._restart = lambda: self.start_game(agent_name)

    def set_adaptive(self, enabled: bool) -> None:
        """La progression commence au niveau classique actuel, ou au plus facile."""
        level = self.difficulty if self.difficulty in LEVELS else LEVELS[0]
        self.progression = AdaptiveDifficulty(level) if enabled else None
        if enabled:
            self.difficulty = level

    def _record_result(self, victory: bool) -> str:
        change = self.progression.record(victory)
        self.difficulty = self.progression.level
        name = CONFIGS[self.difficulty].name.lower()
        if change:
            return f"Deux {'victoires' if victory else 'défaites'} de suite : niveau {name} !"
        return f"Prochaine partie : niveau {name}."

    def start_assisted_game(self, seed: int | None = None) -> None:
        """L'humain joue et peut demander conseil à l'IA."""
        advisor = self._make_agent("mcts", seed)
        self._open_game(
            GameScreen(self, self._config(), seed, label="Assisté par l'IA", advisor=advisor)
        )
        self._restart = self.start_assisted_game

    def start_duel(self, seed: int | None = None) -> None:
        """L'humain joue d'abord, puis l'IA découvre à son tour le même labyrinthe."""
        seed = secrets.randbits(32) if seed is None else seed
        config = self._config()

        def ai_turn(human: Observation) -> None:
            def compare(ai: Observation) -> None:
                self._close_game()
                self.show(ComparisonScreen(self, DuelResult(human, ai)))

            agent = self._make_agent("mcts", seed)
            self._open_game(
                GameScreen(self, config, seed, agent, "Duel : IA MCTS", next_step=("Comparer", compare))
            )

        self._open_game(
            GameScreen(self, config, seed, label="Duel : à vous", next_step=("Au tour de l'IA", ai_turn))
        )
        self._restart = self.start_duel

    def restart_game(self) -> None:
        """Nouveau labyrinthe, avec la même difficulté et le même mode de jeu."""
        self._restart()

    def quit(self) -> None:
        self._running = False

    def _open_game(self, game: GameScreen) -> None:
        self._close_game()
        self._game = game
        self.show(game)

    def _make_agent(self, name: str, seed: int | None) -> BaseAgent:
        """L'agent reçoit une graine dérivée : celle du labyrinthe lui reste inconnue."""
        if name in SEARCH_AGENTS:
            budget = THINKING_TIME_MS[self.ai_profile]
            return make_mcts_agent(agent_seed(seed), self.ai_profile, budget, name)
        return AGENTS[name](agent_seed(seed))

    def _config(self) -> GameConfig:
        config = CONFIGS[self.difficulty]
        return config if self._dynamics else config.without_dynamics()

    def _close_game(self) -> None:
        if self._game:
            self._game.close()
            self._game = None
