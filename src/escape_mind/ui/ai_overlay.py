"""Couche optionnelle expliquant les décisions d'un agent MCTS.

Elle affiche exclusivement le ``DecisionReport`` publié par l'agent. Tant qu'aucun agent
n'en fournit (partie 1), rien n'est dessiné et aucune statistique n'est inventée.
"""

import pygame

from escape_mind.agents.decision_report import DecisionReport
from escape_mind.core.actions import Action
from escape_mind.ui import theme
from escape_mind.ui.renderer import MazeRenderer

ACTION_NAMES = {
    Action.MOVE_UP: "Haut",
    Action.MOVE_DOWN: "Bas",
    Action.MOVE_LEFT: "Gauche",
    Action.MOVE_RIGHT: "Droite",
    Action.INSPECT: "Inspecter",
    Action.WAIT: "Attendre",
}


class AiOverlay:
    def __init__(self) -> None:
        self.visible = True
        self.report: DecisionReport | None = None

    def draw(self, surface: pygame.Surface, renderer: MazeRenderer, scale: float) -> None:
        if not self.visible or self.report is None:
            return
        self._draw_paths(surface, renderer)
        self._draw_statistics(surface, renderer, scale)

    def _draw_paths(self, surface: pygame.Surface, renderer: MazeRenderer) -> None:
        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        width = max(2, renderer.tile_size // 9)
        for path in self.report.simulated_paths:
            points = [renderer.cell_center(position) for position in path]
            if len(points) > 1:
                pygame.draw.lines(layer, (*theme.CYAN, 110), False, points, width)
                pygame.draw.circle(layer, (*theme.CYAN, 190), points[-1], width * 1.6)
        surface.blit(layer, (0, 0))

    def _draw_statistics(self, surface, renderer: MazeRenderer, scale: float) -> None:
        report = self.report
        line, size = round(22 * scale), round(13 * scale)
        rows = sorted(report.action_stats, key=lambda stats: -stats.simulations)
        width, height = round(330 * scale), round(74 * scale) + line * len(rows)
        panel = pygame.Rect(renderer.origin[0] + 8, renderer.origin[1] + 8, width, height)
        theme.draw_panel(surface, panel, alpha=225, border=theme.CYAN)
        x, y = panel.x + 14 * scale, panel.y + 10 * scale
        theme.draw_text(
            surface,
            f"{report.total_simulations} simulations · {report.determinizations} déterminisations",
            round(14 * scale), theme.TEXT, (x, y), bold=True,
        )
        columns = [x, x + 178 * scale, x + 238 * scale, panel.right - 14 * scale]
        y += 28 * scale
        for title, column in zip(("Action", "Simul.", "Succès", "Valeur"), columns):
            anchor = "topleft" if title == "Action" else "topright"
            theme.draw_text(surface, title, size, theme.MUTED, (column, y), anchor=anchor)
        for stats in rows:
            y += line
            chosen = stats.action is report.chosen_action
            color = theme.CYAN if chosen else theme.TEXT
            values = (
                ACTION_NAMES[stats.action] + (" (choisie)" if chosen else ""),
                str(stats.simulations), f"{stats.success_rate:.0%}", f"{stats.mean_value:+.2f}",
            )
            for value, column in zip(values, columns):
                anchor = "topleft" if column == x else "topright"
                theme.draw_text(surface, value, size, color, (column, y), bold=chosen, anchor=anchor)
