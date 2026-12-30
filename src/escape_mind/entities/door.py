"""Portes verrouillées."""

from collections.abc import Collection
from dataclasses import dataclass, replace

from escape_mind.core.enums import EntityType


@dataclass(frozen=True, slots=True)
class Door:
    """Porte ouverte par la clé de même ``key_id``, qui est alors consommée.

    Pour créer plus tard une porte au comportement différent (plusieurs clés,
    interrupteur...), il suffit de redéfinir ``can_open``.
    """

    key_id: str
    is_open: bool = False
    #: Condamnée pour toute la partie : plus aucune clé ne l'ouvre.
    sealed: bool = False

    @property
    def entity_type(self) -> EntityType:
        return EntityType.OPEN_DOOR if self.is_open else EntityType.LOCKED_DOOR

    def can_open(self, keys: Collection[str]) -> bool:
        return self.key_id in keys and not self.sealed

    def opened(self) -> "Door":
        return replace(self, is_open=True)

    def condemned(self) -> "Door":
        return replace(self, is_open=False, sealed=True)
