"""Panneau latéral : énergie, inventaire, statistiques et journal."""

from collections import deque

import pygame

from escape_mind.core.observation import Observation
from escape_mind.entities import Key
from escape_mind.ui import sprites, theme
from escape_mind.ui.controls import AI_CONTROLS_HELP, CONTROLS_HELP
from escape_mind.ui.messages import describe


class Hud:
    def __init__(self, observation: Observation, player_label: str) -> None:
        self._observation = observation
        self._shown_energy = float(observation.energy)
        self._player_label = player_label
        self._messages: deque[tuple[str, theme.Color, int]] = deque(maxlen=12)
        if observation.rules.three_doors:
            for text in (
                "Choisir une porte condamne les deux autres.",
                "C : sans piège, mais il faut la clé.",
                "B : détour, moins de pièges.",
                "A : raccourci, le plus de pièges.",
            ):
                self._messages.append((text, theme.TEXT, 0))
        else:
            self._messages.append(("Trouvez la sortie du labyrinthe.", theme.TEXT, 0))
        self.pause_button = pygame.Rect(0, 0, 0, 0)

    def set_observation(self, observation: Observation) -> None:
        self._observation = observation
        for text, color in describe(observation.events):
            self._messages.append((text, color, observation.turn))

    def update(self, dt: float) -> None:
        difference = self._observation.energy - self._shown_energy
        self._shown_energy += difference * min(1.0, 8 * dt)

    def draw(
        self, surface: pygame.Surface, area: pygame.Rect, scale: float, compact: bool = False
    ) -> None:
        """``compact`` : moins de rappels de touches, pour laisser de la place au journal."""
        theme.draw_panel(surface, area)
        margin = round(18 * scale)
        inner = area.inflate(-2 * margin, -2 * margin)
        y = self._draw_header(surface, inner, scale)
        y = self._draw_energy(surface, inner, y, scale)
        y = self._draw_stats(surface, inner, y, scale)
        y = self._draw_keys(surface, inner, y, scale)
        controls_top = self._draw_controls(
            surface, inner, scale, AI_CONTROLS_HELP if compact else CONTROLS_HELP
        )
        self._draw_journal(surface, inner, y, controls_top, scale)

    def _draw_header(self, surface: pygame.Surface, inner: pygame.Rect, scale: float) -> float:
        rules = self._observation.rules
        theme.draw_text(surface, "ESCAPE MIND", round(22 * scale), theme.TEXT, inner.topleft, bold=True)
        theme.draw_text(
            surface, f"{rules.name}  ·  {self._player_label}", round(14 * scale), theme.MUTED,
            (inner.x, inner.y + 30 * scale),
        )
        size = round(36 * scale)
        self.pause_button = pygame.Rect(inner.right - size, inner.y, size, size)
        hovered = self.pause_button.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(
            surface, theme.VIOLET if hovered else theme.PANEL_LIGHT, self.pause_button,
            border_radius=round(9 * scale),
        )
        for dx in (-0.16, 0.16):
            bar = pygame.Rect(0, 0, max(2, size // 8), round(size * 0.42))
            bar.center = (round(self.pause_button.centerx + dx * size), self.pause_button.centery)
            pygame.draw.rect(surface, theme.TEXT, bar, border_radius=2)
        return inner.y + 62 * scale

    def _draw_energy(self, surface, inner: pygame.Rect, y: float, scale: float) -> float:
        observation = self._observation
        ratio = self._shown_energy / observation.max_energy
        color = theme.mix(theme.RED, theme.CYAN, (ratio - 0.15) / 0.45)
        theme.draw_text(surface, "Énergie", round(15 * scale), theme.MUTED, (inner.x, y))
        theme.draw_text(
            surface, f"{observation.energy} / {observation.max_energy}", round(17 * scale),
            theme.TEXT, (inner.right, y), bold=True, anchor="topright",
        )
        bar = pygame.Rect(inner.x, round(y + 26 * scale), inner.width, round(14 * scale))
        radius = bar.height // 2
        pygame.draw.rect(surface, theme.PANEL_LIGHT, bar, border_radius=radius)
        if observation.energy > 0:
            filled = bar.copy()
            filled.width = max(bar.height, round(bar.width * ratio))
            pygame.draw.rect(surface, color, filled, border_radius=radius)
        return y + 56 * scale

    def _draw_stats(self, surface, inner: pygame.Rect, y: float, scale: float) -> float:
        observation = self._observation
        stats = (
            ("Tour", f"{observation.turn}/{observation.rules.max_turns}"),
            ("Déplacements", str(observation.moves)),
            ("Pièges subis", str(observation.traps_triggered)),
        )
        gap = round(8 * scale)
        width = (inner.width - 2 * gap) // 3
        height = round(54 * scale)
        for index, (label, value) in enumerate(stats):
            box = pygame.Rect(inner.x + index * (width + gap), round(y), width, height)
            pygame.draw.rect(surface, theme.PANEL_LIGHT, box, border_radius=round(9 * scale))
            theme.draw_text(
                surface, value, round(17 * scale), theme.TEXT,
                (box.centerx, box.y + 19 * scale), bold=True, anchor="center",
            )
            theme.draw_text(
                surface, label, round(11.5 * scale), theme.MUTED,
                (box.centerx, box.y + 39 * scale), anchor="center",
            )
        return y + height + 14 * scale

    def _draw_keys(self, surface, inner: pygame.Rect, y: float, scale: float) -> float:
        theme.draw_text(surface, "Clés", round(15 * scale), theme.MUTED, (inner.x, y))
        size, keys = round(32 * scale), self._observation.keys
        if not keys:
            theme.draw_text(
                surface, "aucune", round(15 * scale), theme.MUTED, (inner.right, y), anchor="topright"
            )
        for index, key_id in enumerate(keys):
            x = inner.right - (index + 1) * (size + 4)
            surface.blit(sprites.entity(size, Key(key_id)), (x, y - 6 * scale))
        return y + 36 * scale

    def _draw_controls(self, surface, inner: pygame.Rect, scale: float, controls) -> float:
        line = 20 * scale
        top = inner.bottom - line * len(controls)
        for index, (keys, effect) in enumerate(controls):
            y = top + index * line
            theme.draw_text(surface, keys, round(12.5 * scale), theme.TEXT, (inner.x, y))
            theme.draw_text(
                surface, effect, round(12.5 * scale), theme.MUTED, (inner.right, y), anchor="topright"
            )
        return top

    def _draw_journal(self, surface, inner, y: float, bottom: float, scale: float) -> None:
        pygame.draw.line(surface, theme.BORDER, (inner.x, y), (inner.right, y))
        theme.draw_text(surface, "Journal", round(15 * scale), theme.MUTED, (inner.x, y + 10 * scale))
        top, limit = y + 36 * scale, bottom - 14 * scale
        size, line = round(14 * scale), 21 * scale
        rows: list[tuple[str, theme.Color, bool]] = []
        for text, color, turn in reversed(self._messages):  # plus récent en haut
            recent = turn == self._observation.turn
            wrapped = theme.wrap_text(text, size, inner.width)
            rows += [(part, color, recent) for part in wrapped]
        for index, (text, color, recent) in enumerate(rows):
            line_y = top + index * line
            if line_y + line > limit:
                break
            shown = color if recent else theme.mix(color, theme.PANEL, 0.3)
            theme.draw_text(surface, text, size, shown, (inner.x, line_y))
