"""Génération et contrôle des déterminisations.

Une déterminisation est un monde complet INVENTÉ, compatible avec tout ce que l'agent sait.
"""

from collections import Counter
from dataclasses import dataclass, field
from random import Random

from escape_mind.ai.belief_state import BeliefState
from escape_mind.ai.sampler import InconsistentBelief, SamplingFailure, WorldSampler
from escape_mind.ai.three_doors_sampler import ThreeDoorsSampler
from escape_mind.core.game_state import GameState
from escape_mind.core.hypothetical import find_inconsistencies
from escape_mind.generation.maze_validator import find_cheapest_path, validate_state


def make_sampler(belief_state: BeliefState) -> WorldSampler:
    observation = belief_state.observation
    if observation is not None and observation.rules.three_doors:
        return ThreeDoorsSampler(belief_state)
    return WorldSampler(belief_state)


@dataclass(slots=True)
class DeterminizationDiagnostics:
    """Ce qui s'est passé pendant la dernière génération."""

    requested: int = 0
    generated: int = 0
    attempts: int = 0
    #: Mondes obtenus en relâchant l'éloignement de la sortie et l'espacement des portes.
    relaxed: int = 0
    rejections: Counter[str] = field(default_factory=Counter)

    def messages(self) -> tuple[str, ...]:
        lines = []
        if self.generated < self.requested:
            lines.append(f"{self.generated} monde(s) sur {self.requested} demandés.")
            lines += [f"{count} rejet(s) : {reason}." for reason, count in self.rejections.most_common(3)]
        if self.relaxed:
            lines.append(f"{self.relaxed} monde(s) avec règles de placement assouplies.")
        return tuple(lines)


class DeterminizationGenerator:
    """Tire des mondes jusqu'à en obtenir ``count`` valides, dans la limite des tentatives.

    La moitié des tentatives suit strictement les règles du générateur ; la seconde
    assouplit les règles de placement, jamais les observations. S'il manque des mondes, la
    liste renvoyée est plus courte : aucun monde incompatible n'est fabriqué.
    """

    def __init__(self, attempts_per_world: int = 40) -> None:
        self._attempts_per_world = attempts_per_world
        self.diagnostics = DeterminizationDiagnostics()

    def carry_over(
        self, worlds: list[GameState], belief_state: BeliefState, rng: Random
    ) -> list[GameState]:
        """Parmi des mondes imaginés plus tôt, ceux qui restent compatibles, mis à jour."""
        try:
            sampler = make_sampler(belief_state)
        except InconsistentBelief:
            return []
        updated = [sampler.carry_over(world, rng) for world in worlds]
        return [
            world for world in updated
            if world is not None and not find_inconsistencies(world, belief_state.observation)
        ]

    def generate(self, belief_state: BeliefState, count: int, rng: Random) -> list[GameState]:
        self.diagnostics = report = DeterminizationDiagnostics(requested=count)
        try:
            sampler = make_sampler(belief_state)
        except InconsistentBelief as error:
            report.rejections[str(error)] += 1
            return []
        worlds: list[GameState] = []
        limit = count * self._attempts_per_world
        while len(worlds) < count and report.attempts < limit:
            report.attempts += 1
            strict = 2 * report.attempts <= limit
            try:
                world, initial = sampler.sample(rng, strict)
            except SamplingFailure as error:
                report.rejections[str(error)] += 1
                continue
            except InconsistentBelief as error:
                report.rejections[str(error)] += 1
                break
            reason = self._reject(world, initial, belief_state, strict)
            if reason:
                report.rejections[reason] += 1
                continue
            worlds.append(world)
            report.generated += 1
            report.relaxed += not strict
        return worlds

    @staticmethod
    def _reject(
        world: GameState, initial: GameState, belief: BeliefState, strict: bool
    ) -> str | None:
        """Raison du rejet, ou ``None``.

        La faisabilité est contrôlée au DÉBUT de la partie, comme le fait le générateur. Un
        monde où le joueur ne peut plus gagner depuis sa position actuelle est conservé :
        c'est un risque réel que l'agent doit estimer.
        """
        if find_inconsistencies(world, belief.observation):
            return "contradiction avec une observation"
        possible = validate_state(initial).is_valid if strict else find_cheapest_path(initial)
        return None if possible else "trajet initial impossible ou trop coûteux"
