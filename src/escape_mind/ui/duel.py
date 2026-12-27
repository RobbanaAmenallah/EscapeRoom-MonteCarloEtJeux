"""Mode « Humain contre IA » : même labyrinthe, l'un après l'autre, puis comparaison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pygame

from escape_mind.core.enums import GameStatus
from escape_mind.core.observation import Observation
from escape_mind.ui import theme
from escape_mind.ui.menu import Backdrop
from escape_mind.ui.widgets import Button, ButtonList

if TYPE_CHECKING:
    from escape_mind.ui.app import App


@dataclass(frozen=True, slots=True)
class DuelResult:
    """Observations finales des deux parties."""

    human: Observation
    ai: Observation

    def rows(self) -> list[tuple[str, str, str]]:
        def outcome(o: Observation) -> str:
            return "Victoire" if o.status is GameStatus.VICTORY else "Défaite"

        return [
            ("Résultat", outcome(self.human), outcome(self.ai)),
            ("Énergie restante", str(self.human.energy), str(self.ai.energy)),
            ("Tours", str(self.human.turn), str(self.ai.turn)),
            ("Déplacements", str(self.human.moves), str(self.ai.moves)),
            ("Pièges déclenchés", str(self.human.traps_triggered), str(self.ai.traps_triggered)),
        ]

    def verdict(self) -> str:
        """Une victoire l'emporte sur une défaite ; sinon, l'énergie restante départage."""
        scores = [(o.status is GameStatus.VICTORY, o.energy) for o in (self.human, self.ai)]
        if scores[0] == scores[1]:
            return "Égalité"
        return "Vous l'emportez !" if scores[0] > scores[1] else "L'IA l'emporte"


class ComparisonScreen:
    def __init__(self, app: App, result: DuelResult) -> None:
        self._backdrop, self._result = Backdrop(), result
        self._buttons = ButtonList(
            [Button("Nouveau duel", app.start_duel), Button("Retour au menu", app.show_menu)],
            horizontal=True,
        )

    def handle_event(self, event: pygame.event.Event) -> None:
        self._buttons.handle_event(event)

    def update(self, dt: float) -> None:
        self._backdrop.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self._backdrop.draw(surface)
        scale = theme.ui_scale(surface)
        panel = pygame.Rect(0, 0, round(660 * scale), round(470 * scale))
        panel.center = surface.get_rect().center
        theme.draw_panel(surface, panel, alpha=240, border=theme.CYAN)
        theme.draw_text(
            surface, self._result.verdict(), round(34 * scale), theme.CYAN,
            (panel.centerx, panel.y + 50 * scale), bold=True, anchor="center",
        )
        left, human, ai = panel.x + 50 * scale, panel.x + 420 * scale, panel.right - 50 * scale
        size, y = round(17 * scale), panel.y + 104 * scale
        for title, column in (("Vous", human), ("IA MCTS", ai)):
            theme.draw_text(surface, title, size, theme.VIOLET, (column, y), bold=True, anchor="topright")
        for label, mine, other in self._result.rows():
            y += 38 * scale
            theme.draw_text(surface, label, size, theme.MUTED, (left, y))
            theme.draw_text(surface, mine, size, theme.TEXT, (human, y), bold=True, anchor="topright")
            theme.draw_text(surface, other, size, theme.TEXT, (ai, y), bold=True, anchor="topright")
        theme.draw_text(
            surface, "Même labyrinthe, que l'IA ne connaissait pas à l'avance.", round(13 * scale),
            theme.MUTED, (panel.centerx, y + 48 * scale), anchor="center",
        )
        area = panel.inflate(-70 * scale, 0)
        area.y = panel.bottom - round(78 * scale)
        self._buttons.layout(area, 50 * scale, 14 * scale)
        self._buttons.draw(surface, scale)
