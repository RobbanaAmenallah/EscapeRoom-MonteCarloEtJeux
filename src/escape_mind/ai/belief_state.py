"""Ce que l'agent sait, ce qu'il a su et ce qu'il ignore.

L'``Observation`` contient déjà la carte mémorisée. ``BeliefState`` y ajoute ce qui ne se
lit que dans la succession des tours : objets ramassés, cases traversées sans incident,
anciennes positions des ennemis.
"""

from collections import Counter
from dataclasses import dataclass
from enum import Enum

from escape_mind.core.enums import Terrain
from escape_mind.core.events import EventType, GameEvent
from escape_mind.core.observation import Observation
from escape_mind.core.position import Position
from escape_mind.entities import Enemy, Entity


class Certainty(Enum):
    """Degré de certitude sur le contenu fixe d'une case."""

    UNKNOWN = "unknown"  #: jamais vue
    MAY_HIDE_ANYTHING = "may_hide_anything"  #: vue de loin : piège ou obstacle possible
    MAY_HIDE_TRAP = "may_hide_trap"  #: traversée : un piège probabiliste a pu rater
    CERTAIN = "certain"  #: mur, élément découvert ou case inspectée


@dataclass(frozen=True, slots=True)
class EnemySighting:
    """Information ancienne : l'ennemi a pu bouger depuis ``turn``."""

    enemy: Enemy
    turn: int


class BeliefState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Oublie tout, avant une nouvelle partie."""
        self.observation: Observation | None = None
        #: Faux si des tours ont été manqués : les compteurs ci-dessous sont alors des minimums.
        self.history_is_complete = True
        self.bonuses_collected = 0
        #: Clé ramassée -> case où elle se trouvait.
        self.collected_keys: dict[str, Position] = {}
        #: Nombre d'entrées sans déclenchement dans chaque case.
        self.silent_entries: Counter[Position] = Counter()
        self.enemy_sightings: dict[int, EnemySighting] = {}
        self.events: list[tuple[int, GameEvent]] = []

    def update(self, observation: Observation) -> None:
        """Intègre une observation. La recevoir deux fois ne change rien."""
        previous = self.observation
        if previous is not None and observation.turn < previous.turn:
            self.reset()  # le compteur de tours a reculé : c'est une autre partie
            previous = None
        if previous is not None and observation.turn == previous.turn:
            self.observation = observation
            return
        last_turn = previous.turn if previous is not None else 0
        if observation.turn > last_turn + 1:
            self.history_is_complete = False
        self.observation = observation
        self._record_events(observation)
        for seen in observation.enemies:
            old = self.enemy_sightings.get(seen.enemy.enemy_id)
            if old is None or seen.last_seen_turn >= old.turn:
                sighting = EnemySighting(seen.enemy, seen.last_seen_turn)
                self.enemy_sightings[seen.enemy.enemy_id] = sighting

    def _record_events(self, observation: Observation) -> None:
        triggered = {e.position for e in observation.events if e.type is EventType.TRAP_TRIGGERED}
        for event in observation.events:
            self.events.append((observation.turn, event))
            if event.type is EventType.BONUS_COLLECTED:
                self.bonuses_collected += 1
            elif event.type is EventType.KEY_COLLECTED:
                self.collected_keys[event.key_id] = event.position
            elif event.type is EventType.MOVED and event.position not in triggered:
                self.silent_entries[event.position] += 1

    # --- Lecture ---------------------------------------------------------------

    def get_known_cells(self) -> list[Position]:
        return [p for p, tile in self._tiles() if tile.terrain is not Terrain.UNKNOWN]

    def get_unknown_cells(self) -> list[Position]:
        return [p for p, tile in self._tiles() if tile.terrain is Terrain.UNKNOWN]

    def known_entities(self) -> dict[Position, Entity]:
        """Éléments fixes découverts : clés, portes, pièges et obstacles révélés..."""
        return {p: tile.entity for p, tile in self._tiles() if tile.entity is not None}

    def certainty(self, position: Position) -> Certainty:
        """Une case explorée n'est « sûre » qu'une fois inspectée."""
        tile = self._require().tile_at(position)
        if tile.terrain is Terrain.UNKNOWN:
            return Certainty.UNKNOWN
        # Départ et sortie ne portent jamais d'élément (règle publique).
        if tile.terrain is not Terrain.FLOOR or tile.inspected or tile.entity is not None:
            return Certainty.CERTAIN
        return Certainty.MAY_HIDE_TRAP if tile.visited else Certainty.MAY_HIDE_ANYTHING

    def _tiles(self):
        for r, row in enumerate(self._require().tiles):
            for c, tile in enumerate(row):
                yield Position(r, c), tile

    def _require(self) -> Observation:
        if self.observation is None:
            raise ValueError("BeliefState n'a encore reçu aucune observation.")
        return self.observation
