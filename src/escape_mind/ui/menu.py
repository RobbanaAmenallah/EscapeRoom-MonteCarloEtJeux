"""Menu principal et écran d'aide."""

from __future__ import annotations

from collections.abc import Callable
from math import cos, sin
from random import Random
from typing import TYPE_CHECKING

import pygame

from escape_mind.ai.config import PROFILES
from escape_mind.config import CONFIGS
from escape_mind.core.enums import LEVELS, Difficulty
from escape_mind.generation.maze_generator import carve_perfect_maze
from escape_mind.ui import sprites, theme
from escape_mind.ui.controls import CONTROLS_HELP
from escape_mind.ui.widgets import Button, ButtonList

if TYPE_CHECKING:
    from escape_mind.ui.app import App


PROFILE_LABELS = {"rapide": "Rapide", "standard": "Standard", "avance": "Avancé"}


class Backdrop:
    """Labyrinthe décoratif révélé par deux lumières mobiles."""

    CELL = 34

    def __init__(self) -> None:
        self._time = 0.0
        self._image: pygame.Surface | None = None

    def update(self, dt: float) -> None:
        self._time += dt

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(theme.BACKGROUND)
        if self._image is None or self._image.get_size() != surface.get_size():
            self._image = self._build(*surface.get_size())
        width, height = surface.get_size()
        for color, phase, speed in ((theme.VIOLET, 0.0, 0.21), (theme.CYAN, 2.6, 0.16)):
            angle = phase + self._time * speed
            center = (width * (0.5 + 0.36 * cos(angle)), height * (0.5 + 0.32 * sin(1.7 * angle)))
            diameter = int(min(width, height) * 0.95)
            light = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
            corner = (round(center[0] - diameter / 2), round(center[1] - diameter / 2))
            light.blit(self._image, (-corner[0], -corner[1]))
            light.blit(theme.glow(diameter, color, 150), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(light, corner)

    def _build(self, width: int, height: int) -> pygame.Surface:
        cols, rows = width // self.CELL // 2 * 2 + 3, height // self.CELL // 2 * 2 + 3
        floor = carve_perfect_maze(rows, cols, Random(7))
        image = pygame.Surface((width, height), pygame.SRCALPHA)
        for row in range(rows):
            for col in range(cols):
                if (row, col) not in floor:
                    rect = (col * self.CELL, row * self.CELL, self.CELL - 2, self.CELL - 2)
                    pygame.draw.rect(image, (255, 255, 255, 210), rect, border_radius=5)
        return image


class MenuScreen:
    def __init__(self, app: App) -> None:
        self._app = app
        self._backdrop = Backdrop()
        self._difficulty_button = Button("", lambda: None, on_change=self._change_difficulty)
        self._profile_button = Button("", lambda: None, on_change=self._change_profile)
        self._buttons = ButtonList([
            Button("Nouvelle partie", lambda: app.start_game()),
            self._difficulty_button,
            Button("Mode IA", lambda: app.start_game("mcts"), note="regarder l'IA jouer"),
            Button("IA assistée", lambda: app.start_assisted_game(), note="jouer et demander conseil"),
            Button("Humain contre IA", lambda: app.start_duel(), note="même labyrinthe, chacun son tour"),
            self._profile_button,
            Button("Comment jouer", lambda: app.show(HelpScreen(app, app.show_menu))),
            Button("Quitter", app.quit),
        ])
        self._refresh_labels()

    def _change_profile(self, step: int) -> None:
        names = list(PROFILES)
        self._app.ai_profile = names[(names.index(self._app.ai_profile) + step) % len(names)]
        self._refresh_labels()

    def _change_difficulty(self, step: int) -> None:
        choices = [*Difficulty, None]  # None : niveau adaptatif
        current = None if self._app.progression else self._app.difficulty
        chosen = choices[(choices.index(current) + step) % len(choices)]
        if chosen is None:
            self._app.difficulty = LEVELS[0]
        else:
            self._app.difficulty = chosen
        self._app.set_adaptive(chosen is None)
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        config = CONFIGS[self._app.difficulty]
        self._difficulty_button.label = f"Difficulté : {config.name}"
        self._difficulty_button.note = f"{config.rows} × {config.cols}  ·  énergie {config.initial_energy}"
        if self._app.progression:
            self._difficulty_button.label = "Difficulté : Adaptative"
            self._difficulty_button.note = f"suit vos réussites  ·  actuellement {config.name.lower()}"
        elif config.three_doors:
            self._difficulty_button.label = "Mode : Trois portes"
            self._difficulty_button.note = "raccourci piégé, détour ou clé  ·  un seul choix"
        profile = PROFILES[self._app.ai_profile]
        self._profile_button.label = f"Profil de l'IA : {PROFILE_LABELS[self._app.ai_profile]}"
        self._profile_button.note = (
            f"jusqu'à {profile.num_determinizations} mondes × {profile.iterations_per_world} simulations"
        )

    def handle_event(self, event: pygame.event.Event) -> None:
        self._buttons.handle_event(event)

    def update(self, dt: float) -> None:
        self._backdrop.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self._backdrop.draw(surface)
        scale = theme.ui_scale(surface)
        width, height = surface.get_size()
        title_center = (width / 2, height * 0.12)
        theme.draw_glow(surface, title_center, 620 * scale, theme.VIOLET, 104)
        size = round(74 * scale)
        theme.draw_text(
            surface, "ESCAPE MIND", size, theme.VIOLET,
            (title_center[0] + 3 * scale, title_center[1] + 3 * scale), bold=True, anchor="center",
        )
        theme.draw_text(surface, "ESCAPE MIND", size, theme.TEXT, title_center, bold=True, anchor="center")
        theme.draw_text(
            surface, "Trouvez la sortie avant que vos forces ne vous quittent.", round(18 * scale),
            theme.MUTED, (width / 2, title_center[1] + 58 * scale), anchor="center",
        )
        area = pygame.Rect(0, round(height * 0.25), round(400 * scale), 0)
        area.centerx = width // 2
        self._buttons.layout(area, 55 * scale, 10 * scale)
        self._buttons.draw(surface, scale)


class HelpScreen:
    """Règles, commandes et légende. ``on_close`` décide où revenir."""

    RULES = (
        "Atteignez le portail cyan avec au moins 1 point d'énergie.",
        "Chaque action coûte 1 point, même un déplacement bloqué.",
        "Vous ne voyez qu'à deux cases, jamais à travers les murs.",
        "Inspecter (E) révèle les pièges et obstacles des cases voisines.",
        "Le jeu avance uniquement lorsque vous agissez.",
        "Trois portes : le plan est connu, pas les pièges. En choisir une condamne les autres.",
    )

    def __init__(self, app: App, on_close: Callable[[], None]) -> None:
        self._backdrop = Backdrop()
        self._on_close = on_close
        self._buttons = ButtonList([Button("Retour", on_close)])

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._on_close()
        else:
            self._buttons.handle_event(event)

    def update(self, dt: float) -> None:
        self._backdrop.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self._backdrop.draw(surface)
        scale = theme.ui_scale(surface)
        width, height = surface.get_size()
        panel = pygame.Rect(0, 0, round(1000 * scale), round(600 * scale))
        panel.center = (width // 2, height // 2 - round(20 * scale))
        theme.draw_panel(surface, panel, alpha=238)
        left, top = panel.x + 36 * scale, panel.y + 28 * scale
        theme.draw_text(surface, "Comment jouer", round(32 * scale), theme.TEXT, (left, top), bold=True)

        column = round(430 * scale)
        y = top + 54 * scale
        for rule in self.RULES:
            pygame.draw.circle(surface, theme.CYAN, (round(left + 4 * scale), round(y + 12 * scale)), round(3 * scale))
            for line in theme.wrap_text(rule, round(17 * scale), column - round(20 * scale)):
                theme.draw_text(surface, line, round(17 * scale), theme.TEXT, (left + 18 * scale, y))
                y += 23 * scale
            y += 6 * scale
        y += 8 * scale
        theme.draw_text(surface, "Commandes", round(20 * scale), theme.VIOLET, (left, y), bold=True)
        for keys, effect in CONTROLS_HELP:
            y += 25 * scale
            theme.draw_text(surface, keys, round(16 * scale), theme.TEXT, (left, y), bold=True)
            theme.draw_text(surface, effect, round(16 * scale), theme.MUTED, (left + 205 * scale, y))

        x, y = panel.x + 530 * scale, top + 8 * scale
        theme.draw_text(surface, "Légende", round(20 * scale), theme.VIOLET, (x, y), bold=True)
        y += 42 * scale
        size = round(38 * scale)
        for label, build in sprites.LEGEND:
            surface.blit(build(size), (x, y))
            theme.draw_text(
                surface, label, round(17 * scale), theme.TEXT, (x + size + 16 * scale, y + size / 2),
                anchor="midleft",
            )
            y += 48 * scale

        area = pygame.Rect(0, panel.bottom + round(12 * scale), round(220 * scale), 0)
        area.centerx = width // 2
        self._buttons.layout(area, 46 * scale, 0)
        self._buttons.draw(surface, scale)
