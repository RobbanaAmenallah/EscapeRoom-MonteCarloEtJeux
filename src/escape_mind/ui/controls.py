"""Correspondance entre les touches du clavier et les actions du moteur."""

import pygame

from escape_mind.core.actions import Action

#: ZQSD et WASD sont actifs ensemble : leurs touches n'entrent pas en conflit.
KEY_BINDINGS: dict[int, Action] = {
    pygame.K_UP: Action.MOVE_UP,
    pygame.K_z: Action.MOVE_UP,
    pygame.K_w: Action.MOVE_UP,
    pygame.K_DOWN: Action.MOVE_DOWN,
    pygame.K_s: Action.MOVE_DOWN,
    pygame.K_LEFT: Action.MOVE_LEFT,
    pygame.K_q: Action.MOVE_LEFT,
    pygame.K_a: Action.MOVE_LEFT,
    pygame.K_RIGHT: Action.MOVE_RIGHT,
    pygame.K_d: Action.MOVE_RIGHT,
    pygame.K_e: Action.INSPECT,
    pygame.K_SPACE: Action.WAIT,
}

#: Aide affichée à l'écran.
CONTROLS_HELP: tuple[tuple[str, str], ...] = (
    ("Flèches / ZQSD / WASD", "se déplacer"),
    ("E", "inspecter les environs"),
    ("Espace", "attendre un tour"),
    ("H", "conseil de l'IA (mode assisté)"),
    ("Tab", "détails de l'IA"),
    ("F", "futurs imaginés, par action"),
    ("Échap", "pause"),
)

#: Version courte, quand le panneau de l'IA occupe le bas de l'écran.
AI_CONTROLS_HELP = CONTROLS_HELP[-4:]


def action_from_event(event: pygame.event.Event) -> Action | None:
    """Une pression de touche donne au plus une action : le jeu reste au tour par tour."""
    if event.type != pygame.KEYDOWN:
        return None
    return KEY_BINDINGS.get(event.key)
