"""Dangers fixes : pièges, obstacles cachés et zones dangereuses."""

from dataclasses import dataclass, replace

from escape_mind.core.enums import EntityType, TrapKind


@dataclass(frozen=True, slots=True)
class Trap:
    """Piège déclenché en entrant dans la case, invisible tant que ``revealed`` est faux."""

    kind: TrapKind
    damage: int
    probability: float = 1.0
    single_use: bool = False
    revealed: bool = False
    active: bool = True

    @property
    def entity_type(self) -> EntityType:
        return EntityType.TRAP

    def reveal(self) -> "Trap":
        return replace(self, revealed=True)

    def triggered(self) -> "Trap":
        """Piège après déclenchement : révélé, et désarmé s'il est à usage unique."""
        return replace(self, revealed=True, active=not self.single_use)


@dataclass(frozen=True, slots=True)
class HiddenObstacle:
    """Mur invisible : bloque le passage, mais ressemble à du sol avant sa découverte."""

    revealed: bool = False

    @property
    def entity_type(self) -> EntityType:
        return EntityType.HIDDEN_OBSTACLE

    def reveal(self) -> "HiddenObstacle":
        return replace(self, revealed=True)


@dataclass(frozen=True, slots=True)
class HazardZone:
    """Passage périodiquement dangereux. Son état dépend du tour, jamais du temps réel."""

    damage: int
    period: int
    active_turns: int
    phase: int = 0

    @property
    def entity_type(self) -> EntityType:
        return EntityType.HAZARD_ZONE

    def is_active(self, turn: int) -> bool:
        return (turn + self.phase) % self.period < self.active_turns
