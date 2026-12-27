"""Explication des décisions de l'IA : chemins supposés sur la carte et tableau des actions.

Affiche exclusivement le ``DecisionReport`` publié par l'agent. Sans rapport, aucune valeur
n'est dessinée ni inventée.
"""

import pygame

from escape_mind.agents.decision_report import ActionStats, DecisionReport
from escape_mind.core.actions import MOVE_DELTAS, Action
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
#: Taux de réussite simulé au-dessus duquel une option est favorable, au-dessous défavorable.
FAVOURABLE, UNFAVOURABLE = 0.6, 0.3
PANEL_HEIGHT = 292


def outlook_color(stats: ActionStats) -> theme.Color:
    """Vert : favorable. Orange : incertain. Rouge : défavorable. Selon les simulations."""
    if stats.success_rate >= FAVOURABLE:
        return theme.GREEN
    return theme.RED if stats.success_rate <= UNFAVOURABLE else theme.ORANGE


class AiOverlay:
    def __init__(self, hint: str = "", recommends: bool = False) -> None:
        self.visible = True
        self.thinking = False
        self.report: DecisionReport | None = None
        self._hint = hint
        self._recommends = recommends
        self._time = 0.0

    def update(self, dt: float) -> None:
        self._time += dt

    # --- Sur le labyrinthe -----------------------------------------------------

    def draw(self, surface: pygame.Surface, renderer: MazeRenderer, scale: float) -> None:
        """Chemins imaginés : translucides et cyan, jamais confondus avec la carte réelle."""
        if not self.visible or self.report is None:
            return
        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        width = max(2, renderer.tile_size // 9)
        for path in self.report.simulated_paths:
            points = [renderer.cell_center(position) for position in path]
            if len(points) > 1:
                pygame.draw.lines(layer, (*theme.CYAN, 110), False, points, width)
                pygame.draw.circle(layer, (*theme.CYAN, 190), points[-1], width * 1.6)
        if self._recommends:
            self._draw_recommendation(layer, renderer)
        surface.blit(layer, (0, 0))

    def _draw_recommendation(self, layer: pygame.Surface, renderer: MazeRenderer) -> None:
        """Entoure la case conseillée, ou le personnage si l'IA propose de rester."""
        origin = renderer.player_cell
        target = origin.shifted(*MOVE_DELTAS.get(self.report.chosen_action, (0, 0)))
        stats = next(
            (s for s in self.report.action_stats if s.action is self.report.chosen_action), None
        )
        color = outlook_color(stats) if stats else theme.VIOLET
        radius = max(4, round(renderer.tile_size * 0.42))
        pygame.draw.circle(
            layer, (*color, 230), renderer.cell_center(target), radius, max(2, radius // 5)
        )

    # --- Panneau ---------------------------------------------------------------

    def draw_panel(self, surface: pygame.Surface, area: pygame.Rect, scale: float) -> None:
        theme.draw_panel(surface, area, border=theme.CYAN)
        x, y = area.x + 16 * scale, area.y + 12 * scale
        right = area.right - 16 * scale
        theme.draw_text(surface, "Raisonnement de l'IA", round(16 * scale), theme.TEXT, (x, y), bold=True)
        y += 24 * scale
        report = self.report
        small = round(12 * scale)
        if self.thinking:
            status = "Réflexion en cours" + "." * (1 + int(3 * self._time) % 3)
        elif report is not None:
            status = f"{report.total_simulations} simulations · {report.determinizations} mondes supposés"
            status += f" · {report.computation_time_ms / 1000:.1f} s"
        else:
            status = self._hint
        theme.draw_text(surface, status, small, theme.CYAN if self.thinking else theme.MUTED, (x, y))
        if report is None:
            return
        y += 24 * scale
        bar_left, value_right = x + 82 * scale, right - 38 * scale
        for title, column, anchor in (
            ("Action", x, "topleft"), ("Réussite", bar_left, "topleft"),
            ("Valeur", value_right, "topright"), ("Essais", right, "topright"),
        ):
            theme.draw_text(surface, title, small, theme.MUTED, (column, y), anchor=anchor)
        rows = sorted(report.action_stats, key=lambda stats: -stats.mean_value)
        for stats in rows:
            y += 23 * scale
            self._draw_row(surface, stats, x, y, bar_left, value_right, right, scale)
        y += 28 * scale
        for line in self._captions():
            for part in theme.wrap_text(line, round(11 * scale), round(right - x)):
                if y + 14 * scale > area.bottom:
                    return
                theme.draw_text(surface, part, round(11 * scale), theme.MUTED, (x, y))
                y += 14 * scale

    def _draw_row(self, surface, stats, x, y, bar_left, value_right, right, scale: float) -> None:
        chosen = stats.action is self.report.chosen_action
        size, color = round(12.5 * scale), outlook_color(stats)
        if chosen:
            band = pygame.Rect(
                round(x - 7 * scale), round(y - 2 * scale), round(right - x + 14 * scale), round(21 * scale)
            )
            pygame.draw.rect(surface, theme.PANEL_LIGHT, band, border_radius=6)
            pygame.draw.rect(surface, theme.CYAN, band, width=1, border_radius=6)
        theme.draw_text(surface, ACTION_NAMES[stats.action], size, theme.TEXT, (x, y), bold=chosen)
        bar = pygame.Rect(round(bar_left), round(y + 5 * scale), round(38 * scale), round(8 * scale))
        pygame.draw.rect(surface, theme.BACKGROUND, bar, border_radius=3)
        filled = bar.copy()
        filled.width = round(bar.width * stats.success_rate)
        pygame.draw.rect(surface, color, filled, border_radius=3)
        theme.draw_text(
            surface, f"{stats.success_rate:.0%}", size, color, (bar.right + 5 * scale, y)
        )
        theme.draw_text(
            surface, f"{stats.mean_value:+.2f}", size, theme.TEXT, (value_right, y), anchor="topright"
        )
        theme.draw_text(
            surface, str(stats.simulations), size, theme.MUTED, (right, y), anchor="topright"
        )

    def _captions(self) -> list[str]:
        """Risque de l'option choisie, avertissements de l'agent et rappel des limites."""
        report = self.report
        captions = [
            f"Échec simulé : {stats.defeat_rate:.0%}. Écart entre mondes : {stats.deviation:.2f}."
            for stats in report.action_stats if stats.action is report.chosen_action
        ]
        captions.append("Estimations sur des mondes supposés, sans garantie. En cyan : chemins imaginés.")
        return [*captions, *report.messages]
