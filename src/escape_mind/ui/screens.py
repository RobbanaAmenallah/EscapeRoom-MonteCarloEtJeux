"""Écran de jeu, avec ses fenêtres de pause et de fin de partie."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING

import pygame

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.agents.decision_report import DecisionReport
from escape_mind.config import GameConfig
from escape_mind.core.actions import Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.environment import Environment
from escape_mind.core.observation import Observation
from escape_mind.ui import theme
from escape_mind.ui.ai_overlay import PANEL_HEIGHT, AiOverlay
from escape_mind.ui.controls import action_from_event
from escape_mind.ui.hud import Hud
from escape_mind.ui.menu import HelpScreen
from escape_mind.ui.messages import DEFEAT_MESSAGES
from escape_mind.ui.renderer import MazeRenderer
from escape_mind.ui.widgets import Button, ButtonList

if TYPE_CHECKING:
    from escape_mind.ui.app import App

#: Temps minimal entre deux actions d'un agent, pour que le public puisse suivre.
AGENT_DELAY = 0.3
#: Attente avant l'écran de fin, le temps de voir la dernière animation.
END_DELAY = 0.8


def _decide(agent: BaseAgent, observation: Observation) -> tuple[Action, DecisionReport | None]:
    """Exécutée dans le fil de l'agent : n'utilise que l'observation, immuable."""
    return agent.choose_action(observation), agent.last_report


class GameScreen:
    """Relie l'environnement à l'affichage.

    Le monde n'avance que dans ``_play``, appelé une fois par touche pressée ou par
    décision d'agent. Dessiner une image ne fait jamais avancer la partie.
    """

    def __init__(
        self,
        app: App,
        config: GameConfig,
        seed: int | None = None,
        agent: BaseAgent | None = None,
        label: str = "",
        advisor: BaseAgent | None = None,
        next_step: tuple[str, Callable[[Observation], None]] | None = None,
        on_end: Callable[[bool], str] | None = None,
    ) -> None:
        """``agent`` joue seul ; ``advisor`` conseille un humain à sa demande.

        ``next_step`` : (texte, action) du premier bouton de fin, au lieu de « Rejouer ».
        ``on_end`` : prévenu une fois du résultat, renvoie une phrase pour l'écran de fin.
        """
        self._app = app
        self._agent, self._advisor = agent, advisor
        self._environment = Environment(config)
        self._observation = self._environment.reset(seed)
        self._renderer = MazeRenderer(self._observation)
        self._hud = Hud(self._observation, label or "Joueur")
        hint = "Appuyez sur H pour demander conseil." if advisor else "En attente d'une décision."
        self._overlay = AiOverlay(hint, recommends=advisor is not None)
        self._on_end, self._end_note = on_end, ""
        self._paused = False
        self._end_time = 0.0
        self._agent_time = 0.0
        #: Calcul en cours et observation sur laquelle il porte.
        self._decision: tuple[Future, Observation] | None = None
        self._thinker = agent or advisor
        self._executor = ThreadPoolExecutor(max_workers=1) if self._thinker else None
        if self._thinker:
            self._thinker.start_episode()
            self._executor.submit(self._thinker.observe, self._observation)
        self._pause_buttons = ButtonList([
            Button("Reprendre", self._toggle_pause),
            Button("Comment jouer", lambda: app.show(HelpScreen(app, lambda: app.show(self)))),
            Button("Nouveau labyrinthe", app.restart_game),
            Button("Retour au menu", app.show_menu),
        ])
        first_button = Button("Rejouer", app.restart_game)
        if next_step:
            first_button = Button(next_step[0], lambda: next_step[1](self._observation))
        self._end_buttons = ButtonList(
            [first_button, Button("Retour au menu", app.show_menu)],
            horizontal=True,
        )

    @property
    def _show_end(self) -> bool:
        return self._observation.is_terminal and self._end_time >= END_DELAY

    def close(self) -> None:
        """Interrompt l'agent lorsqu'on quitte la partie ; son résultat ne sera jamais lu."""
        if self._executor:
            self._decision = None
            self._thinker.cancel()
            self._executor.shutdown(wait=False, cancel_futures=True)

    # --- Événements ----------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if self._show_end:
            self._end_buttons.handle_event(event)
            return
        if self._observation.is_terminal:
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._toggle_pause()
        elif self._paused:
            self._pause_buttons.handle_event(event)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._hud.pause_button.collidepoint(event.pos):
                self._toggle_pause()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self._overlay.visible = not self._overlay.visible
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_f:
            self._overlay.next_focus()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_h and self._advisor:
            self._ask()
        elif self._agent is None:
            action = action_from_event(event)
            if action is not None:
                self._play(action)

    def _toggle_pause(self) -> None:
        self._paused = not self._paused
        self._pause_buttons.focus = 0

    # --- Déroulement de la partie --------------------------------------------

    def _play(self, action: Action) -> None:
        """Joue exactement un tour."""
        self._observation = self._environment.step(action).observation
        self._renderer.set_observation(self._observation)
        self._hud.set_observation(self._observation)
        if self._advisor:
            self._forget_advice()
        if self._observation.is_terminal and self._on_end:
            self._end_note = self._on_end(self._observation.status is GameStatus.VICTORY)

    def _ask(self) -> None:
        """Fait réfléchir l'IA dans un autre fil : la fenêtre reste fluide."""
        if self._decision is None and not self._observation.is_terminal:
            future = self._executor.submit(_decide, self._thinker, self._observation)
            self._decision = future, self._observation

    def _take_decision(self) -> tuple[Action, DecisionReport | None] | None:
        """Résultat du calcul, s'il est prêt et porte encore sur la situation actuelle."""
        if self._decision is None or not self._decision[0].done():
            return None
        future, observation = self._decision
        self._decision = None
        return future.result() if observation is self._observation else None

    def _forget_advice(self) -> None:
        """Le joueur a agi : le conseil est périmé, mais l'IA doit connaître ce tour."""
        if self._decision:
            self._decision[0].cancel()
            self._thinker.cancel()
            self._decision = None
        self._overlay.report = None
        self._executor.submit(self._thinker.observe, self._observation)

    def _update_agent(self, dt: float) -> None:
        self._agent_time += dt
        self._ask()
        if self._agent_time >= AGENT_DELAY and (decision := self._take_decision()):
            action, self._overlay.report = decision
            self._agent_time = 0.0
            self._play(action)

    def update(self, dt: float) -> None:
        if self._paused:
            return
        self._renderer.update(dt)
        self._hud.update(dt)
        self._overlay.update(dt)
        if self._observation.is_terminal:
            self._end_time += dt
        elif self._agent:
            self._update_agent(dt)
        elif self._advisor and (decision := self._take_decision()):
            self._overlay.report = decision[1]
        self._overlay.thinking = self._decision is not None

    # --- Dessin --------------------------------------------------------------

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(theme.BACKGROUND)
        scale = theme.ui_scale(surface)
        width, height = surface.get_size()
        margin = round(16 * scale)
        panel_width = round(300 * scale)
        panel = pygame.Rect(width - panel_width - margin, margin, panel_width, height - 2 * margin)
        maze_area = pygame.Rect(margin, margin, panel.left - 2 * margin, height - 2 * margin)
        self._renderer.draw(surface, maze_area)
        self._overlay.draw(surface, self._renderer, scale)
        explained = self._thinker is not None and self._overlay.visible
        if explained:
            details = panel.copy()
            details.height = round(PANEL_HEIGHT * scale)
            details.bottom = panel.bottom
            panel.height -= details.height + margin // 2
            self._overlay.draw_panel(surface, details, scale)
        self._hud.draw(surface, panel, scale, compact=explained)
        if self._show_end:
            self._draw_end(surface, scale)
        elif self._paused:
            self._draw_pause(surface, scale)

    def _draw_dialog(self, surface, scale: float, width: int, height: int, color) -> pygame.Rect:
        veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        veil.fill((*theme.BACKGROUND, 176))
        surface.blit(veil, (0, 0))
        panel = pygame.Rect(0, 0, round(width * scale), round(height * scale))
        panel.center = surface.get_rect().center
        theme.draw_glow(surface, panel.center, panel.width * 1.7, color, 72)
        theme.draw_panel(surface, panel, border=color)
        return panel

    def _draw_pause(self, surface: pygame.Surface, scale: float) -> None:
        panel = self._draw_dialog(surface, scale, 400, 370, theme.VIOLET)
        theme.draw_text(
            surface, "Pause", round(34 * scale), theme.TEXT,
            (panel.centerx, panel.y + 46 * scale), bold=True, anchor="center",
        )
        area = panel.inflate(-70 * scale, 0)
        area.y = panel.y + round(92 * scale)
        self._pause_buttons.layout(area, 52 * scale, 12 * scale)
        self._pause_buttons.draw(surface, scale)

    def _draw_end(self, surface: pygame.Surface, scale: float) -> None:
        observation = self._observation
        victory = observation.status is GameStatus.VICTORY
        color = theme.CYAN if victory else theme.RED
        panel = self._draw_dialog(surface, scale, 560, 420, color)
        title = "Vous êtes libre !" if victory else "Partie perdue"
        message = (
            "Vous avez trouvé la sortie du labyrinthe."
            if victory
            else DEFEAT_MESSAGES[observation.defeat_cause]
        )
        theme.draw_text(
            surface, title, round(38 * scale), color, (panel.centerx, panel.y + 52 * scale),
            bold=True, anchor="center",
        )
        theme.draw_text(
            surface, message, round(17 * scale), theme.TEXT, (panel.centerx, panel.y + 96 * scale),
            anchor="center",
        )
        statistics = (
            ("Énergie restante", f"{observation.energy} / {observation.max_energy}"),
            ("Déplacements", str(observation.moves)),
            ("Tours", str(observation.turn)),
            ("Pièges déclenchés", str(observation.traps_triggered)),
            ("Graine du labyrinthe", str(self._environment.reveal_seed())),
        )
        left, right = panel.x + 70 * scale, panel.right - 70 * scale
        y = panel.y + 136 * scale
        for label, value in statistics:
            theme.draw_text(surface, label, round(17 * scale), theme.MUTED, (left, y))
            theme.draw_text(
                surface, value, round(17 * scale), theme.TEXT, (right, y), bold=True, anchor="topright"
            )
            y += 34 * scale
        if self._end_note:
            theme.draw_text(
                surface, self._end_note, round(15 * scale), theme.VIOLET, (panel.centerx, y + 10 * scale),
                bold=True, anchor="center",
            )
        area = panel.inflate(-70 * scale, 0)
        area.y = panel.bottom - round(84 * scale)
        self._end_buttons.layout(area, 52 * scale, 14 * scale)
        self._end_buttons.draw(surface, scale)
