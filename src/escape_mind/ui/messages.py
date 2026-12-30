"""Traduction des événements du moteur en phrases affichables."""

from escape_mind.core.enums import DefeatCause
from escape_mind.core.events import EventType, GameEvent
from escape_mind.generation.three_doors import DOOR_LETTERS
from escape_mind.ui import theme
from escape_mind.ui.theme import Color

#: Événements trop fréquents pour mériter une ligne dans le journal.
_SILENT = {EventType.MOVED, EventType.WAITED, EventType.VICTORY, EventType.DEFEAT}

DEFEAT_MESSAGES: dict[DefeatCause, str] = {
    DefeatCause.EXHAUSTION: "Vos forces vous ont abandonné dans l'obscurité.",
    DefeatCause.TRAP: "Un piège a consumé votre dernière énergie.",
    DefeatCause.ENEMY: "Un spectre a absorbé votre dernière énergie.",
    DefeatCause.HAZARD: "Une zone dangereuse vous a été fatale.",
    DefeatCause.TURN_LIMIT: "Le labyrinthe s'est refermé : limite de tours atteinte.",
}


def describe(events: tuple[GameEvent, ...]) -> list[tuple[str, Color]]:
    """Messages d'un tour. Une inspection sans découverte est signalée comme telle."""
    lines = [_describe_event(event) for event in events if event.type not in _SILENT]
    types = {event.type for event in events}
    if EventType.INSPECTED in types and not types & {
        EventType.TRAP_REVEALED, EventType.OBSTACLE_REVEALED
    }:
        lines.append(("Rien de caché autour de vous.", theme.MUTED))
    return [line for line in lines if line is not None]


def _describe_event(event: GameEvent) -> tuple[str, Color] | None:
    key_name = theme.KEY_NAMES.get(event.key_id or "", "")
    match event.type:
        case EventType.BLOCKED_BY_WALL:
            return "Un mur bloque le passage.", theme.MUTED
        case EventType.BLOCKED_BY_DOOR:
            return f"Il faut la clé {key_name}.", theme.KEY_COLORS[event.key_id]
        case EventType.BLOCKED_BY_OBSTACLE:
            return "Le passage est obstrué.", theme.ORANGE
        case EventType.OBSTACLE_REVEALED:
            return "Obstacle caché découvert !", theme.ORANGE
        case EventType.DOOR_OPENED:
            return f"La porte {key_name} s'ouvre.", theme.KEY_COLORS[event.key_id]
        case EventType.DOOR_SEALED:
            return f"La porte {DOOR_LETTERS.get(event.key_id, '')} se condamne.", theme.MUTED
        case EventType.KEY_COLLECTED:
            return f"Clé {key_name} ramassée.", theme.KEY_COLORS[event.key_id]
        case EventType.BONUS_COLLECTED:
            return f"Énergie récupérée : +{event.amount}.", theme.GREEN
        case EventType.TRAP_TRIGGERED:
            return f"Piège déclenché : -{event.amount} énergie !", theme.RED
        case EventType.TRAP_REVEALED:
            return "Piège repéré à proximité.", theme.ORANGE
        case EventType.HAZARD_DAMAGE:
            return f"Zone dangereuse : -{event.amount} énergie.", theme.MAGENTA
        case EventType.ENEMY_CONTACT:
            return f"Un spectre vous frappe : -{event.amount} !", theme.RED
        case EventType.TURN_LIMIT:
            return "Limite de tours atteinte.", theme.RED
    return None
