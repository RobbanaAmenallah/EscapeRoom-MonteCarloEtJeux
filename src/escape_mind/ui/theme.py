"""Couleurs, polices et effets lumineux partagés par tous les écrans."""

from functools import lru_cache

import pygame

from escape_mind.core.actions import Action

Color = tuple[int, int, int]

BACKGROUND: Color = (9, 7, 18)
PANEL: Color = (20, 16, 36)
PANEL_LIGHT: Color = (33, 27, 58)
BORDER: Color = (62, 50, 104)
TEXT: Color = (232, 228, 246)
MUTED: Color = (178, 171, 208)
VIOLET: Color = (164, 104, 255)
CYAN: Color = (72, 224, 236)
RED: Color = (255, 92, 108)
ORANGE: Color = (255, 160, 76)
GREEN: Color = (96, 232, 156)
MAGENTA: Color = (238, 72, 190)

#: Couleur des futurs imaginés selon leur première action (jamais celle d'un danger).
ACTION_COLORS: dict[Action, Color] = {
    Action.MOVE_UP: (104, 156, 255),
    Action.MOVE_RIGHT: (255, 170, 70),
    Action.MOVE_DOWN: (240, 96, 206),
    Action.MOVE_LEFT: (206, 226, 84),
    Action.INSPECT: (240, 238, 250),
    Action.WAIT: (150, 142, 178),
}

KEY_COLORS: dict[str, Color] = {
    "violet": (184, 122, 255),
    "cyan": (72, 224, 236),
    "amber": (255, 196, 84),
    "emerald": (92, 228, 146),
}
KEY_NAMES = {"violet": "violette", "cyan": "cyan", "amber": "ambre", "emerald": "émeraude"}

_FONT_FAMILIES = "segoeui,helveticaneue,notosans,dejavusans,arial"


def mix(a: Color, b: Color, ratio: float) -> Color:
    """Couleur intermédiaire : ``a`` pour 0, ``b`` pour 1."""
    ratio = max(0.0, min(1.0, ratio))
    return tuple(round(x + (y - x) * ratio) for x, y in zip(a, b))


@lru_cache(maxsize=64)
def font(size: int, bold: bool = False) -> pygame.font.Font:
    return pygame.font.SysFont(_FONT_FAMILIES, max(10, size), bold=bold)


def ui_scale(surface: pygame.Surface) -> float:
    """Facteur d'agrandissement de l'interface selon la taille de la fenêtre."""
    width, height = surface.get_size()
    return max(0.62, min(1.8, width / 1180, height / 740))


def draw_text(
    surface: pygame.Surface,
    text: str,
    size: int,
    color: Color,
    position: tuple[float, float],
    *,
    bold: bool = False,
    anchor: str = "topleft",
    alpha: int = 255,
) -> pygame.Rect:
    """Écrit ``text`` ; ``anchor`` est le nom d'un attribut de ``pygame.Rect``."""
    image = font(size, bold).render(text, True, color)
    if alpha < 255:
        image.set_alpha(alpha)
    rect = image.get_rect(**{anchor: (round(position[0]), round(position[1]))})
    surface.blit(image, rect)
    return rect


def wrap_text(text: str, size: int, width: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and font(size).size(candidate)[0] > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    return [*lines, current] if current else lines


def draw_panel(
    surface: pygame.Surface, rect: pygame.Rect, *, alpha: int = 255, border: Color = BORDER
) -> None:
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(layer, (*PANEL, alpha), layer.get_rect(), border_radius=14)
    pygame.draw.rect(layer, border, layer.get_rect(), width=1, border_radius=14)
    surface.blit(layer, rect)


@lru_cache(maxsize=8)
def _falloff() -> pygame.Surface:
    """Disque blanc de 128 px dont l'opacité décroît doucement vers le bord."""
    size = 128
    image = pygame.Surface((size, size), pygame.SRCALPHA)
    center = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5 / center
            strength = max(0.0, 1.0 - distance) ** 1.7
            image.set_at((x, y), (255, 255, 255, round(255 * strength)))
    return image


@lru_cache(maxsize=128)
def glow(diameter: int, color: Color, alpha: int = 255) -> pygame.Surface:
    """Halo lumineux coloré, à dessiner avec un ``blit`` normal."""
    image = pygame.transform.smoothscale(_falloff(), (max(2, diameter), max(2, diameter)))
    image.fill((*color, alpha), special_flags=pygame.BLEND_RGBA_MULT)
    return image


def draw_glow(
    surface: pygame.Surface, center: tuple[float, float], diameter: float, color: Color, alpha: int
) -> None:
    image = glow(int(diameter) // 4 * 4, color, max(0, min(255, alpha // 8 * 8)))
    surface.blit(image, image.get_rect(center=(round(center[0]), round(center[1]))))
