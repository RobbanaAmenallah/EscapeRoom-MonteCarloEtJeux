"""Objets ramassés automatiquement en entrant dans leur case."""

from dataclasses import dataclass

from escape_mind.core.enums import EntityType


@dataclass(frozen=True, slots=True)
class Key:
    key_id: str

    @property
    def entity_type(self) -> EntityType:
        return EntityType.KEY


@dataclass(frozen=True, slots=True)
class EnergyBonus:
    amount: int

    @property
    def entity_type(self) -> EntityType:
        return EntityType.ENERGY_BONUS
