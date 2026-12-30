"""Agent principal : déterminisations + MCTS (Perfect Information Monte Carlo).

À chaque tour : mettre à jour les connaissances, imaginer K mondes compatibles, lancer une
recherche MCTS indépendante dans chacun, moyenner les valeurs, jouer la meilleure action.

L'agent ne reçoit que des ``Observation``. Il n'a accès ni à ``Environment``, ni à l'état
réel, ni à la graine du labyrinthe.
"""

import threading
import time
from random import Random

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.agents.decision_report import ActionStats, DecisionReport, SimulatedFuture
from escape_mind.agents.heuristic_agent import heuristic_action
from escape_mind.ai.aggregation import aggregate, is_significantly_better, select_action
from escape_mind.ai.belief_state import BeliefState
from escape_mind.ai.config import PROFILES, MCTSConfig
from escape_mind.ai.determinization import DeterminizationGenerator
from escape_mind.ai.flat_monte_carlo import FlatMonteCarlo
from escape_mind.ai.information_set import InformationSetMCTS
from escape_mind.ai.mcts import MCTS, SearchResult
from escape_mind.ai.world_view import seen_cells
from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.game_state import GameState
from escape_mind.core.observation import Observation
from escape_mind.core.position import Position

#: Nombre de chemins simulés transmis à l'interface.
MAX_SHOWN_PATHS = 4
#: Part maximale du budget de temps consacrée à imaginer les mondes.
GENERATION_SHARE = 0.4


class MCTSAgent(BaseAgent):
    def __init__(self, config: MCTSConfig = PROFILES["standard"]) -> None:
        self.config = config
        self.belief = BeliefState()
        self._generator = DeterminizationGenerator(config.attempts_per_world)
        self._mcts = FlatMonteCarlo(config) if config.search == "flat" else MCTS(config)
        self._cancelled = threading.Event()
        self.reset()

    def reset(self) -> None:
        """Repart de zéro : connaissances, rapport et générateur aléatoire de l'agent."""
        self.belief.reset()
        self._worlds: list[GameState] = []
        #: Case quittée par le dernier pas d'un détour en cours.
        self._detour_from: Position | None = None
        self._known_cells = 0
        self._report: DecisionReport | None = None
        seed = self.config.seed
        self._rng = Random() if seed is None else Random(f"escape-mind:agent:{seed}")

    def start_episode(self) -> None:
        self.reset()

    def observe(self, observation: Observation) -> None:
        self.belief.update(observation)

    def cancel(self) -> None:
        self._cancelled.set()

    @property
    def last_report(self) -> DecisionReport | None:
        return self._report

    def get_last_decision_report(self) -> DecisionReport | None:
        return self._report

    def choose_action(self, observation: Observation) -> Action:
        self._cancelled.clear()
        begin = time.perf_counter()
        self.belief.update(observation)
        messages: list[str] = []
        worlds = self._imagine_worlds(begin, messages)
        self._worlds = worlds if self.config.keep_worlds else []
        results = self._search(worlds, observation, begin, messages)

        summary = aggregate(results)
        action = select_action(summary, self.config.aggregation, self.config.caution)
        reference = self._reference_action(observation)
        threshold = self.config.switch_threshold
        if action is None:
            action = reference
            messages.append("Aucune simulation possible : décision heuristique.")
        elif threshold is not None and action is not reference:
            if not is_significantly_better(results, action, reference, threshold):
                action = reference
                messages.append("Écart non significatif : action de référence conservée.")
        self._remember_detour(observation, action, reference)
        self._report = DecisionReport(
            chosen_action=action,
            action_stats=tuple(
                ActionStats(
                    item.action, item.visits, item.success_rate, item.mean_value,
                    item.defeat_rate, item.deviation, item.worlds,
                )
                for item in summary
            ),
            determinizations=len(results),
            simulated_paths=tuple(
                result.actions[action].best_path for result in results if action in result.actions
            )[:MAX_SHOWN_PATHS],
            computation_time_ms=1000 * (time.perf_counter() - begin),
            messages=tuple(messages),
            futures=tuple(
                SimulatedFuture(tried, path, status)
                for result in results
                for tried, stats in result.actions.items()
                for path, status in stats.futures
            ),
        )
        return action

    def _reference_action(self, observation: Observation) -> Action:
        """Action heuristique, qui poursuit un détour décidé par MCTS au lieu de l'annuler."""
        if len(seen_cells(observation)) != self._known_cells:
            self._detour_from = None  # le détour a révélé quelque chose : il est terminé
        return heuristic_action(observation, self._rng, self._detour_from)

    def _remember_detour(self, observation: Observation, action: Action, reference: Action) -> None:
        self._known_cells = len(seen_cells(observation))
        if action in MOVE_DELTAS and (action is not reference or self._detour_from is not None):
            self._detour_from = observation.position

    def _imagine_worlds(self, begin: float, messages: list[str]) -> list[GameState]:
        """Déterminisations, une par une pour respecter le budget de temps."""
        config, budget = self.config, self.config.time_budget_ms
        worlds = self._generator.carry_over(self._worlds, self.belief, self._rng)
        missing = config.num_determinizations - len(worlds)
        if budget is None:
            if missing:
                worlds += self._generator.generate(self.belief, missing, self._rng)
                messages += self._generator.diagnostics.messages()
            return worlds
        limit = begin + GENERATION_SHARE * budget / 1000
        for _ in range(missing):
            if worlds and (time.perf_counter() >= limit or self._cancelled.is_set()):
                messages.append(f"Budget de temps : {len(worlds)} monde(s) imaginé(s).")
                break
            found = self._generator.generate(self.belief, 1, self._rng)
            if not found:
                messages += self._generator.diagnostics.messages()
                break
            worlds += found
        return worlds

    def _search(
        self, worlds: list[GameState], observation: Observation, begin: float, messages: list[str]
    ) -> list[SearchResult]:
        """Une recherche par monde, ou un arbre commun à tous avec ``information_set``.

        Le temps restant est partagé équitablement entre les mondes.
        """
        config, seen = self.config, seen_cells(observation)
        end = None if config.time_budget_ms is None else begin + config.time_budget_ms / 1000
        results = []
        separate = worlds
        if config.search == "information_set":
            separate = []
            results = InformationSetMCTS(config).search(
                worlds, observation.available_actions, Random(self._rng.getrandbits(64)), seen,
                deadline=end, should_stop=self._cancelled.is_set,
            )
            results = [result for result in results if result.iterations]
        for index, world in enumerate(separate):
            deadline = None
            if end is not None:
                now = time.perf_counter()
                deadline = now + max(0.0, end - now) / (len(worlds) - index)
            result = self._mcts.search(
                world, observation.available_actions, Random(self._rng.getrandbits(64)),
                seen=seen, deadline=deadline, should_stop=self._cancelled.is_set,
            )
            if result.iterations:
                results.append(result)
        expected = len(worlds) * config.iterations_per_world
        done = sum(result.iterations for result in results)
        if end is not None and done < expected:
            messages.append(f"Budget de temps : {done} simulations sur {expected}.")
        return results
