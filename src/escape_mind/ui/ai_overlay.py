"""Explication des décisions de l'IA : futurs imaginés sur la carte et tableau des actions.

Chaque couleur correspond à une première action. Les simulations qui partagent un passage
s'y additionnent : plus il est large et lumineux, plus il apparaît dans les futurs de l'action.

Affiche exclusivement le ``DecisionReport`` publié par l'agent. Sans rapport, aucune valeur
n'est dessinée ni inventée.
"""

from collections import Counter
from dataclasses import dataclass, field
from math import sqrt

import pygame

from escape_mind.agents.decision_report import ActionStats, DecisionReport
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.position import Position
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
PANEL_HEIGHT = 306
#: Décalage de chaque couleur, en part de case : les futurs restent côte à côte, sans se masquer.
LANES: dict[Action, tuple[float, float]] = {
    Action.MOVE_UP: (-0.21, -0.21), Action.MOVE_LEFT: (-0.13, 0.13), Action.WAIT: (-0.04, -0.04),
    Action.INSPECT: (0.04, 0.04), Action.MOVE_RIGHT: (0.13, -0.13), Action.MOVE_DOWN: (0.21, 0.21),
}


@dataclass(slots=True)
class FutureMap:
    """Futurs d'une première action, additionnés passage par passage."""

    count: int = 0
    #: Nombre de simulations empruntant chaque passage entre deux cases voisines.
    passages: Counter[tuple[Position, Position]] = field(default_factory=Counter)
    victories: Counter[Position] = field(default_factory=Counter)
    defeats: Counter[Position] = field(default_factory=Counter)


def gather_futures(report: DecisionReport) -> dict[Action, FutureMap]:
    """Sans le détail des simulations, seuls les chemins de l'action choisie sont disponibles."""
    futures = [(f.action, f.path, f.status) for f in report.futures] or [
        (report.chosen_action, path, GameStatus.RUNNING) for path in report.simulated_paths
    ]
    maps: dict[Action, FutureMap] = {}
    for action, path, status in futures:
        future = maps.setdefault(action, FutureMap())
        future.count += 1
        # Un passage emprunté plusieurs fois par la même simulation ne compte qu'une fois.
        future.passages.update({(min(a, b), max(a, b)) for a, b in zip(path, path[1:])})
        if status is GameStatus.VICTORY:
            future.victories[path[-1]] += 1
        elif status is GameStatus.DEFEAT:
            future.defeats[path[-1]] += 1
    return maps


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
        #: Action dont les futurs sont affichés seuls, ou ``None`` pour tous les déplacements.
        self.focus: Action | None = None
        self._futures: tuple[DecisionReport, dict[Action, FutureMap]] | None = None
        self._layer: tuple[tuple, pygame.Surface] | None = None

    def _is_shown(self, action: Action) -> bool:
        """Par défaut, les déplacements : rester sur place mène aux mêmes chemins qu'eux."""
        return action is self.focus or (self.focus is None and action in MOVE_DELTAS)

    def next_focus(self) -> None:
        """Tous les déplacements, puis chacune à son tour."""
        choices = [None, *LANES]
        if self.report is not None:
            tried = {stats.action for stats in self.report.action_stats}
            choices = [None, *(action for action in LANES if action in tried)]
        index = choices.index(self.focus) if self.focus in choices else -1
        self.focus = choices[(index + 1) % len(choices)]

    def update(self, dt: float) -> None:
        self._time += dt

    # --- Sur le labyrinthe -----------------------------------------------------

    def draw(self, surface: pygame.Surface, renderer: MazeRenderer, scale: float) -> None:
        """Futurs imaginés : translucides, jamais confondus avec la carte réelle."""
        if not self.visible or self.report is None:
            return
        if self._futures is None or self._futures[0] is not self.report:
            self._futures, self._layer = (self.report, gather_futures(self.report)), None
        key = (surface.get_size(), renderer.origin, renderer.tile_size, self.focus)
        if self._layer is None or self._layer[0] != key:
            layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            maps = self._futures[1]
            still = not any(action in MOVE_DELTAS for action in maps)  # aucun déplacement simulé
            for action in LANES:
                if action in maps and (self._is_shown(action) or (self.focus is None and still)):
                    self._draw_futures(layer, renderer, action, maps[action])
            self._layer = key, layer
        surface.blit(self._layer[1], (0, 0))
        if self._recommends:
            layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            self._draw_recommendation(layer, renderer)
            surface.blit(layer, (0, 0))

    def _draw_futures(
        self, layer: pygame.Surface, renderer: MazeRenderer, action: Action, future: FutureMap
    ) -> None:
        color, size = theme.ACTION_COLORS[action], renderer.tile_size
        shift = LANES[action] if self.focus is None else (0.0, 0.0)

        def place(cell: Position) -> tuple[int, int]:
            x, y = renderer.cell_center(cell)
            return round(x + shift[0] * size), round(y + shift[1] * size)

        # Les passages rares d'abord : les plus empruntés restent visibles par-dessus.
        for (a, b), count in sorted(future.passages.items(), key=lambda item: item[1]):
            share = sqrt(count / future.count)
            width = max(1, round(size * (0.04 + 0.10 * share)))
            pygame.draw.line(layer, (*color, round(30 + 215 * share)), place(a), place(b), width)
        for ends, victory in ((future.defeats, False), (future.victories, True)):
            for cell, count in ends.items():
                x, y = place(cell)
                radius = max(2, round(size * (0.08 + 0.14 * sqrt(count / future.count))))
                if victory:
                    pygame.draw.circle(layer, (*color, 255), (x, y), radius)
                else:
                    for side in (-1, 1):
                        pygame.draw.line(
                            layer, (*theme.RED, 210), (x - radius, y - side * radius),
                            (x + radius, y + side * radius), max(1, size // 16),
                        )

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
        bar_left, value_right = x + 92 * scale, right - 46 * scale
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
        dot = round(x + 4 * scale), round(y + 8 * scale)
        shown = self._is_shown(stats.action)
        pygame.draw.circle(
            surface, theme.ACTION_COLORS[stats.action], dot, max(3, round(4.5 * scale)), 0 if shown else 1
        )
        theme.draw_text(
            surface, ACTION_NAMES[stats.action], size, theme.TEXT, (x + 13 * scale, y), bold=chosen
        )
        bar = pygame.Rect(round(bar_left), round(y + 5 * scale), round(32 * scale), round(8 * scale))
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
        shown = "une couleur par direction" if self.focus is None else ACTION_NAMES[self.focus].lower()
        captions.append(f"Futurs affichés : {shown} (F pour changer). Rond : sortie. Croix : échec.")
        captions.append("Estimations sur des mondes supposés, sans garantie.")
        return [*captions, *report.messages]
