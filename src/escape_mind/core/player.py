"""Personnage et ressources."""

from dataclasses import dataclass

from escape_mind.core.enums import DefeatCause, GameStatus
from escape_mind.core.position import Position


@dataclass(slots=True)
class Player:
    """État du personnage. Mutable, mais toujours dupliqué par ``GameState.copy``."""

    position: Position
    energy: int
    max_energy: int
    keys: tuple[str, ...] = ()
    turns: int = 0
    moves: int = 0
    traps_triggered: int = 0
    status: GameStatus = GameStatus.RUNNING
    defeat_cause: DefeatCause | None = None

    def copy(self) -> "Player":
        return Player(
            self.position, self.energy, self.max_energy, self.keys, self.turns,
            self.moves, self.traps_triggered, self.status, self.defeat_cause,
        )

    def restore(self, amount: int) -> int:
        """Rend de l'énergie sans dépasser le maximum et renvoie le gain effectif."""
        gained = min(amount, self.max_energy - self.energy)
        self.energy += gained
        return gained

    def without_key(self, key_id: str) -> tuple[str, ...]:
        """Inventaire après consommation d'un seul exemplaire de ``key_id``."""
        keys = list(self.keys)
        keys.remove(key_id)
        return tuple(keys)
