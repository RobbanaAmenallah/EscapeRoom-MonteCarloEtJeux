"""Graphismes originaux, dessinés par le code : aucun fichier image n'est nécessaire.

Chaque dessin utilise des coordonnées entre 0 et 1. Il est tracé en quatre fois plus
grand puis réduit, ce qui lisse les contours. Les résultats sont mis en cache.
"""

from collections.abc import Callable, Sequence
from functools import lru_cache
from math import cos, pi, sin

import pygame

from escape_mind.core.enums import TrapKind
from escape_mind.entities import (
    Door,
    EnergyBonus,
    Entity,
    HazardZone,
    HiddenObstacle,
    Key,
    Trap,
)
from escape_mind.ui import theme
from escape_mind.ui.theme import Color, mix

_SUPERSAMPLING = 4
Point = tuple[float, float]


class _Canvas:
    """Surface de dessin en coordonnées normalisées."""

    def __init__(self, size: int) -> None:
        self.size = size * _SUPERSAMPLING
        self.surface = pygame.Surface((self.size, self.size), pygame.SRCALPHA)

    def _point(self, point: Point) -> Point:
        return point[0] * self.size, point[1] * self.size

    def _width(self, width: float) -> int:
        return max(1, round(width * self.size)) if width else 0

    def circle(self, color, center: Point, radius: float, width: float = 0) -> None:
        pygame.draw.circle(
            self.surface, color, self._point(center), radius * self.size, self._width(width)
        )

    def polygon(self, color, points: Sequence[Point]) -> None:
        pygame.draw.polygon(self.surface, color, [self._point(p) for p in points])

    def line(self, color, start: Point, end: Point, width: float) -> None:
        a, b = self._point(start), self._point(end)
        pygame.draw.line(self.surface, color, a, b, self._width(width))
        for point in (a, b):
            pygame.draw.circle(self.surface, color, point, self._width(width) / 2)

    def rect(self, color, x, y, w, h, radius: float = 0, width: float = 0) -> None:
        s = self.size
        pygame.draw.rect(
            self.surface, color, (x * s, y * s, w * s, h * s),
            self._width(width), border_radius=round(radius * s),
        )

    def finish(self, size: int) -> pygame.Surface:
        return pygame.transform.smoothscale(self.surface, (size, size))


# --- Terrain -----------------------------------------------------------------


@lru_cache(maxsize=64)
def floor(size: int, variant: int) -> pygame.Surface:
    canvas = _Canvas(size)
    base = [(66, 59, 98), (62, 55, 93), (70, 62, 102)][variant % 3]
    canvas.rect(mix(base, (0, 0, 0), 0.35), 0, 0, 1, 1)
    canvas.rect(base, 0.03, 0.03, 0.94, 0.94, radius=0.07)
    canvas.rect(mix(base, (255, 255, 255), 0.06), 0.06, 0.06, 0.88, 0.05, radius=0.02)
    crack = mix(base, (0, 0, 0), 0.25)
    if variant % 3 == 1:
        canvas.line(crack, (0.2, 0.72), (0.38, 0.6), 0.025)
        canvas.line(crack, (0.38, 0.6), (0.46, 0.68), 0.025)
    elif variant % 3 == 2:
        canvas.line(crack, (0.7, 0.2), (0.82, 0.36), 0.025)
    return canvas.finish(size)


@lru_cache(maxsize=32)
def wall(size: int, has_front: bool) -> pygame.Surface:
    """``has_front`` : un sol connu se trouve en dessous, on montre la face avant."""
    canvas = _Canvas(size)
    top = (92, 76, 142)
    canvas.rect(mix(top, (0, 0, 0), 0.45), 0, 0, 1, 1)
    height = 0.62 if has_front else 1.0
    canvas.rect(top, 0.02, 0.02, 0.96, height - 0.04, radius=0.06)
    canvas.rect(mix(top, (255, 255, 255), 0.22), 0.05, 0.04, 0.9, 0.05, radius=0.02)
    canvas.rect(mix(top, (0, 0, 0), 0.12), 0.14, 0.18, 0.72, height - 0.34, radius=0.06)
    if has_front:
        front, mortar = (54, 43, 90), (33, 26, 58)
        canvas.rect(front, 0, 0.64, 1, 0.36)
        canvas.line(mortar, (0, 0.82), (1, 0.82), 0.03)
        for x, y in ((0.5, 0.64), (0.22, 0.82), (0.78, 0.82)):
            canvas.line(mortar, (x, y), (x, y + 0.18), 0.03)
    return canvas.finish(size)


@lru_cache(maxsize=16)
def start_mark(size: int) -> pygame.Surface:
    canvas = _Canvas(size)
    canvas.circle((*theme.VIOLET, 120), (0.5, 0.5), 0.34, 0.04)
    canvas.circle((*theme.VIOLET, 70), (0.5, 0.5), 0.22, 0.03)
    for i in range(4):
        angle = pi / 4 + i * pi / 2
        inner = (0.5 + 0.22 * cos(angle), 0.5 + 0.22 * sin(angle))
        outer = (0.5 + 0.34 * cos(angle), 0.5 + 0.34 * sin(angle))
        canvas.line((*theme.VIOLET, 120), inner, outer, 0.03)
    return canvas.finish(size)


@lru_cache(maxsize=128)
def portal(size: int, frame: int) -> pygame.Surface:
    """Sortie : portail cyan animé sur 24 images."""
    canvas = _Canvas(size)
    canvas.circle((18, 60, 82), (0.5, 0.5), 0.42)
    canvas.circle(theme.CYAN, (0.5, 0.5), 0.42, 0.06)
    for arm in range(3):
        for step in range(9):
            angle = 2 * pi * (arm / 3 + step / 22 - frame / 72)
            radius = 0.05 + 0.034 * step
            color = mix((240, 255, 255), theme.CYAN, step / 9)
            canvas.circle(color, (0.5 + radius * cos(angle), 0.5 + radius * sin(angle)), 0.032)
    canvas.circle((240, 255, 255), (0.5, 0.5), 0.07)
    return canvas.finish(size)


# --- Entités -----------------------------------------------------------------


def _draw_key(canvas: _Canvas, color: Color) -> None:
    dark = mix(color, (0, 0, 0), 0.55)
    for tint, offset in ((dark, 0.03), (color, 0.0)):
        canvas.circle(tint, (0.33, 0.4 + offset), 0.16, 0.075)
        canvas.line(tint, (0.46, 0.48 + offset), (0.78, 0.67 + offset), 0.075)
        canvas.line(tint, (0.78, 0.67 + offset), (0.72, 0.79 + offset), 0.065)
        canvas.line(tint, (0.64, 0.59 + offset), (0.58, 0.7 + offset), 0.065)


def _draw_door(canvas: _Canvas, door: Door) -> None:
    color = theme.KEY_COLORS[door.key_id]
    frame = mix(color, (24, 18, 40), 0.45)
    if door.is_open:
        canvas.rect(frame, 0.04, 0.04, 0.12, 0.92, radius=0.04)
        canvas.rect(frame, 0.84, 0.04, 0.12, 0.92, radius=0.04)
        return
    canvas.rect(frame, 0.04, 0.04, 0.92, 0.92, radius=0.1)
    canvas.rect((38, 29, 58), 0.13, 0.13, 0.74, 0.8, radius=0.05)
    for x in (0.32, 0.5, 0.68):
        canvas.line((24, 18, 40), (x, 0.17), (x, 0.88), 0.025)
    canvas.rect(color, 0.33, 0.45, 0.34, 0.27, radius=0.06)
    canvas.circle(color, (0.5, 0.44), 0.13, 0.055)
    canvas.circle((24, 18, 40), (0.5, 0.56), 0.05)
    canvas.line((24, 18, 40), (0.5, 0.57), (0.5, 0.65), 0.035)


def _draw_trap(canvas: _Canvas, trap: Trap) -> None:
    color = {
        TrapKind.ENERGY: theme.RED,
        TrapKind.PROBABILISTIC: theme.ORANGE,
        TrapKind.SINGLE_USE: (255, 220, 96),
    }[trap.kind]
    if not trap.active:
        color = (112, 106, 134)
    canvas.rect(mix(color, (0, 0, 0), 0.75), 0.1, 0.1, 0.8, 0.8, radius=0.1)
    canvas.rect(color, 0.1, 0.1, 0.8, 0.8, radius=0.1, width=0.035)
    if not trap.active:
        canvas.line(color, (0.32, 0.32), (0.68, 0.68), 0.06)
        canvas.line(color, (0.68, 0.32), (0.32, 0.68), 0.06)
    elif trap.kind is TrapKind.ENERGY:  # trois pointes
        for x, top in ((0.28, 0.42), (0.5, 0.24), (0.72, 0.42)):
            canvas.polygon(color, [(x - 0.1, 0.78), (x, top), (x + 0.1, 0.78)])
    elif trap.kind is TrapKind.PROBABILISTIC:  # dé
        for x, y in ((0.32, 0.32), (0.68, 0.32), (0.5, 0.5), (0.32, 0.68), (0.68, 0.68)):
            canvas.circle(color, (x, y), 0.075)
    else:  # éclair
        canvas.polygon(
            color,
            [(0.56, 0.2), (0.3, 0.54), (0.47, 0.54), (0.42, 0.8), (0.7, 0.44), (0.53, 0.44)],
        )


def _draw_obstacle(canvas: _Canvas) -> None:
    for points, tint in (
        ([(0.14, 0.86), (0.2, 0.42), (0.34, 0.3), (0.46, 0.86)], 0.35),
        ([(0.56, 0.86), (0.66, 0.38), (0.78, 0.3), (0.88, 0.86)], 0.25),
        ([(0.3, 0.88), (0.38, 0.24), (0.52, 0.1), (0.64, 0.26), (0.7, 0.88)], 0.0),
    ):
        canvas.polygon(mix((132, 142, 214), (20, 14, 40), tint), points)
    canvas.polygon((196, 206, 255), [(0.38, 0.24), (0.52, 0.1), (0.5, 0.86), (0.42, 0.86)])


def _draw_bonus(canvas: _Canvas) -> None:
    canvas.circle((*theme.GREEN, 60), (0.5, 0.5), 0.36)
    canvas.polygon(mix(theme.GREEN, (0, 0, 0), 0.35), [(0.5, 0.16), (0.76, 0.5), (0.5, 0.84), (0.24, 0.5)])
    canvas.polygon(theme.GREEN, [(0.5, 0.16), (0.76, 0.5), (0.5, 0.5), (0.24, 0.5)])
    canvas.polygon((224, 255, 238), [(0.5, 0.16), (0.5, 0.5), (0.24, 0.5)])


def _draw_hazard(canvas: _Canvas, active: bool) -> None:
    if active:
        canvas.rect((*theme.MAGENTA, 120), 0.05, 0.05, 0.9, 0.9, radius=0.1)
    color = theme.MAGENTA if active else (136, 74, 128)
    canvas.rect(color, 0.05, 0.05, 0.9, 0.9, radius=0.1, width=0.04)
    canvas.polygon(color, [(0.5, 0.2), (0.82, 0.76), (0.18, 0.76)])
    canvas.polygon((40, 16, 48), [(0.5, 0.32), (0.71, 0.69), (0.29, 0.69)])
    canvas.line(color, (0.5, 0.45), (0.5, 0.55), 0.06)
    canvas.circle(color, (0.5, 0.635), 0.035)


@lru_cache(maxsize=256)
def entity(size: int, item: Entity, hazard_active: bool = False) -> pygame.Surface:
    canvas = _Canvas(size)
    if isinstance(item, Key):
        _draw_key(canvas, theme.KEY_COLORS[item.key_id])
    elif isinstance(item, Door):
        _draw_door(canvas, item)
    elif isinstance(item, Trap):
        _draw_trap(canvas, item)
    elif isinstance(item, HiddenObstacle):
        _draw_obstacle(canvas)
    elif isinstance(item, EnergyBonus):
        _draw_bonus(canvas)
    elif isinstance(item, HazardZone):
        _draw_hazard(canvas, hazard_active)
    return canvas.finish(size)


# --- Personnages -------------------------------------------------------------


@lru_cache(maxsize=16)
def player(size: int) -> pygame.Surface:
    """Explorateur encapuchonné portant une lanterne."""
    canvas = _Canvas(size)
    canvas.circle((0, 0, 0, 90), (0.5, 0.86), 0.2)
    cloak = (104, 70, 190)
    canvas.polygon(cloak, [(0.5, 0.2), (0.72, 0.5), (0.8, 0.88), (0.2, 0.88), (0.28, 0.5)])
    canvas.polygon(mix(cloak, (0, 0, 0), 0.3), [(0.5, 0.2), (0.28, 0.5), (0.2, 0.88), (0.42, 0.88)])
    canvas.circle(mix(cloak, (255, 255, 255), 0.18), (0.5, 0.34), 0.22)
    canvas.circle((20, 14, 36), (0.5, 0.37), 0.155)
    for x in (0.44, 0.56):
        canvas.circle(theme.CYAN, (x, 0.37), 0.032)
    canvas.line((214, 190, 140), (0.74, 0.52), (0.84, 0.56), 0.035)
    canvas.circle((255, 214, 128), (0.84, 0.66), 0.09)
    canvas.circle((255, 246, 214), (0.84, 0.66), 0.05)
    return canvas.finish(size)


@lru_cache(maxsize=16)
def enemy(size: int, stunned: bool) -> pygame.Surface:
    """Spectre ; gris et yeux clos lorsqu'il est étourdi."""
    canvas = _Canvas(size)
    body = (120, 116, 140) if stunned else (214, 58, 92)
    canvas.circle(body, (0.5, 0.42), 0.27)
    canvas.polygon(
        body,
        [(0.23, 0.42), (0.77, 0.42), (0.8, 0.86), (0.68, 0.74), (0.59, 0.88),
         (0.5, 0.75), (0.41, 0.88), (0.32, 0.74), (0.2, 0.86)],
    )
    for x in (0.4, 0.6):
        if stunned:
            canvas.line((40, 34, 56), (x - 0.06, 0.42), (x + 0.06, 0.42), 0.04)
        else:
            canvas.circle((255, 240, 200), (x, 0.42), 0.07)
            canvas.circle((40, 8, 24), (x, 0.44), 0.035)
    return canvas.finish(size)


@lru_cache(maxsize=16)
def ghost_enemy(size: int) -> pygame.Surface:
    """Dernière position connue d'un ennemi hors de vue."""
    image = enemy(size, False).copy()
    image.set_alpha(110)
    return image


#: Fabriques ``taille -> image`` utilisées par la légende de l'écran d'aide.
LEGEND: tuple[tuple[str, Callable[[int], pygame.Surface]], ...] = (
    ("Sortie du labyrinthe", lambda s: portal(s, 0)),
    ("Clé : ramassée automatiquement", lambda s: entity(s, Key("cyan"))),
    ("Porte : exige la clé de sa couleur", lambda s: entity(s, Door("cyan"))),
    ("Bonus d'énergie", lambda s: entity(s, EnergyBonus(1))),
    ("Piège énergétique : à chaque passage", lambda s: entity(s, Trap(TrapKind.ENERGY, 1, revealed=True))),
    ("Piège aléatoire : une chance sur deux", lambda s: entity(s, Trap(TrapKind.PROBABILISTIC, 1, revealed=True))),
    ("Piège à usage unique", lambda s: entity(s, Trap(TrapKind.SINGLE_USE, 1, revealed=True))),
    ("Obstacle caché, une fois découvert", lambda s: entity(s, HiddenObstacle(True))),
    ("Zone dangereuse : rose vif = active", lambda s: entity(s, HazardZone(1, 2, 1), True)),
    ("Spectre : gris = étourdi", lambda s: enemy(s, False)),
)
