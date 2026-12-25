"""Boutons et listes de boutons utilisables à la souris ou au clavier."""

from collections.abc import Callable
from dataclasses import dataclass, field

import pygame

from escape_mind.ui import theme


@dataclass
class Button:
    label: str
    on_click: Callable[[], None]
    enabled: bool = True
    note: str = ""
    #: Si défini, le bouton est un sélecteur : reçoit -1 ou +1 (flèches gauche et droite).
    on_change: Callable[[int], None] | None = None
    rect: pygame.Rect = field(default_factory=lambda: pygame.Rect(0, 0, 0, 0))

    def draw(self, surface: pygame.Surface, scale: float, focused: bool) -> None:
        if self.enabled:
            fill = theme.mix(theme.PANEL_LIGHT, theme.VIOLET, 0.45 if focused else 0.0)
            border = theme.CYAN if focused else theme.BORDER
            color = theme.TEXT
        else:
            fill, border, color = theme.PANEL, theme.PANEL_LIGHT, theme.MUTED
        radius = round(12 * scale)
        pygame.draw.rect(surface, fill, self.rect, border_radius=radius)
        pygame.draw.rect(surface, border, self.rect, width=2 if focused else 1, border_radius=radius)
        center = self.rect.center
        if self.note:
            center = (center[0], center[1] - 9 * scale)
            note_position = (self.rect.centerx, self.rect.centery + 13 * scale)
            theme.draw_text(
                surface, self.note, round(13 * scale), theme.MUTED, note_position, anchor="center"
            )
        theme.draw_text(surface, self.label, round(19 * scale), color, center, bold=True, anchor="center")
        if self.on_change:
            for side in (-1, 1):
                x = self.rect.centerx + side * (self.rect.width / 2 - 22 * scale)
                y, size = self.rect.centery, 7 * scale
                points = [(x + side * size, y), (x - side * size, y - size), (x - side * size, y + size)]
                pygame.draw.polygon(surface, theme.CYAN if focused else theme.MUTED, points)


class ButtonList:
    """Colonne ou ligne de boutons avec navigation au clavier."""

    def __init__(self, buttons: list[Button], horizontal: bool = False) -> None:
        self.buttons = buttons
        self.focus = 0
        self._horizontal = horizontal

    def layout(self, area: pygame.Rect, height: float, gap: float) -> None:
        """Répartit les boutons dans ``area`` à partir de son bord supérieur gauche."""
        count = len(self.buttons)
        width = (area.width - gap * (count - 1)) / count if self._horizontal else area.width
        for index, button in enumerate(self.buttons):
            x = area.x + index * (width + gap) if self._horizontal else area.x
            y = area.y if self._horizontal else area.y + index * (height + gap)
            button.rect = pygame.Rect(round(x), round(y), round(width), round(height))

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEMOTION:
            hovered = self._button_at(event.pos)
            if hovered is not None and self.buttons[hovered].enabled:
                self.focus = hovered
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            clicked = self._button_at(event.pos)
            if clicked is not None and self.buttons[clicked].enabled:
                button = self.buttons[clicked]
                if button.on_change:
                    button.on_change(-1 if event.pos[0] < button.rect.centerx else 1)
                else:
                    button.on_click()
        elif event.type == pygame.KEYDOWN:
            self._handle_key(event.key)

    def _handle_key(self, key: int) -> None:
        button = self.buttons[self.focus]
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if button.on_change:
                button.on_change(1)
            else:
                button.on_click()
        elif key in (pygame.K_LEFT, pygame.K_RIGHT) and button.on_change:
            button.on_change(-1 if key == pygame.K_LEFT else 1)
        elif key in (pygame.K_UP, pygame.K_LEFT):
            self._move_focus(-1)
        elif key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_TAB):
            self._move_focus(1)

    def _move_focus(self, step: int) -> None:
        for _ in self.buttons:
            self.focus = (self.focus + step) % len(self.buttons)
            if self.buttons[self.focus].enabled:
                return

    def _button_at(self, point: tuple[int, int]) -> int | None:
        for index, button in enumerate(self.buttons):
            if button.rect.collidepoint(point):
                return index
        return None

    def draw(self, surface: pygame.Surface, scale: float) -> None:
        for index, button in enumerate(self.buttons):
            button.draw(surface, scale, index == self.focus)
