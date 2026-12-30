"""Déterminisations du mode « Trois portes ».

Le plan est connu : seule la position des pièges est à imaginer. Chaque piège manquant est tiré
selon la règle publique (``shortcut_risk``), corrigée par ce que le personnage a vécu : une case
inspectée est sûre, une case traversée sans dommage ne peut cacher qu'un piège probabiliste.
"""

from random import Random

from escape_mind.ai.belief_state import BeliefState, Certainty
from escape_mind.ai.sampler import InconsistentBelief, SamplingFailure, WorldSampler
from escape_mind.core.enums import Terrain, TrapKind
from escape_mind.core.game_state import GameState
from escape_mind.core.hypothetical import build_hypothetical_state
from escape_mind.core.maze import Maze
from escape_mind.core.position import Position
from escape_mind.entities import Door, Key, Trap
from escape_mind.generation.three_doors import LOCKED, all_traps, trap_weights


class ThreeDoorsSampler(WorldSampler):
    """Réutilise ``carry_over`` : seul le tirage d'un monde neuf est différent."""

    def __init__(self, belief: BeliefState) -> None:
        observation = belief.observation
        if observation is None:
            raise InconsistentBelief("aucune observation reçue")
        self._belief, self._observation, self._rules = belief, observation, observation.rules
        self._entities = belief.known_entities()
        self._seen = set(belief.get_known_cells())
        if len(self._seen) != observation.rows * observation.cols:
            raise InconsistentBelief("le plan devrait être entièrement connu")
        walkable = {
            p for p in self._seen if observation.tile_at(p).terrain is not Terrain.WALL
        }
        self._start = observation.find_terrain(Terrain.START)[0]
        exit_ = observation.find_terrain(Terrain.EXIT)[0]
        self._maze = Maze.from_floor(
            observation.rows, observation.cols, walkable, self._start, exit_
        )
        self._weights = trap_weights(self._rules, walkable, self._start, exit_, self._entities)
        found = [e.kind for e in self._entities.values() if isinstance(e, Trap)]
        self._missing = all_traps(self._rules)
        for kind in found:
            self._missing.remove(next(trap for trap in self._missing if trap.kind is kind))

    def sample(self, rng: Random, strict: bool = True) -> tuple[GameState, GameState]:
        entities = dict(self._entities)
        for trap in self._missing:
            cells, weights = [], []
            for cell, weight in self._weights.items():
                if cell not in entities and (chance := self._compatible(cell, trap)):
                    cells.append(cell)
                    weights.append(weight * chance)
            if not cells:
                raise SamplingFailure("pas assez de place pour les pièges")
            entities[rng.choices(cells, weights)[0]] = trap
        world = build_hypothetical_state(self._observation, self._maze, entities)
        return world, self._at_the_beginning(world)

    def _compatible(self, cell: Position, trap: Trap) -> float:
        """Probabilité de ce que le personnage a observé, si ``trap`` était dans ``cell``."""
        certainty = self._belief.certainty(cell)
        if certainty is Certainty.CERTAIN:
            return 0.0
        if certainty is not Certainty.MAY_HIDE_TRAP:
            return 1.0
        if trap.kind is not TrapKind.PROBABILISTIC:
            return 0.0
        return (1.0 - trap.probability) ** self._entries(cell)

    def _at_the_beginning(self, world: GameState) -> GameState:
        entities = dict(world.entities)
        for cell, entity in world.entities.items():
            if isinstance(entity, Door):
                entities[cell] = Door(entity.key_id, is_open=entity.key_id != LOCKED)
            elif isinstance(entity, Trap):
                entities[cell] = Trap(
                    entity.kind, entity.damage, entity.probability, entity.single_use
                )
        for color, cell in self._belief.collected_keys.items():
            entities[cell] = Key(color)
        return GameState.initial(world.maze, world.config, entities)
