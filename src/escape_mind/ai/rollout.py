"""Troisième étape de MCTS : jouer rapidement la suite d'une partie hypothétique.

Trois politiques :

- ``random`` : loi uniforme sur les actions tentables (référence expérimentale) ;
- ``heuristic`` : explore comme un joueur qui ne connaît que ce qu'il a vu dans la simulation ;
- ``informed`` : suit le trajet minimal du monde supposé. Elle EXPLOITE donc une hypothèse
  que le vrai joueur ne peut pas vérifier ; elle n'existe que pour mesurer cet effet.
"""

from collections.abc import Set
from dataclasses import dataclass
from random import Random

from escape_mind.ai.config import MCTSConfig
from escape_mind.ai.evaluation import evaluate_cutoff
from escape_mind.ai.explorer import action_towards, chosen_exit, is_frontier, plan_path, step_along
from escape_mind.ai.world_view import WorldView
from escape_mind.core.actions import Action
from escape_mind.core.enums import GameStatus
from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position, neighbours
from escape_mind.core.reward import RewardContext
from escape_mind.core.transition import advance_in_place, available_actions
from escape_mind.entities import Door, EnergyBonus, Key

#: Éléments visibles à distance, qui peuvent devenir un objectif.
_VISIBLE_KINDS = (Key, Door, EnergyBonus)


@dataclass(slots=True)
class RolloutResult:
    value: float  #: retour actualisé depuis l'état de départ du rollout
    status: GameStatus  #: ``RUNNING`` si la simulation a été interrompue
    path: list[Position]
    steps: int


class _HeuristicPolicy:
    """Garde un itinéraire tant qu'aucune découverte ne le remet en cause."""

    def __init__(
        self, view: WorldView, seen: set[Position], rng: Random, noise: float,
        came_from: Position | None,
    ) -> None:
        self._view, self._seen, self._rng, self._noise = view, seen, rng, noise
        #: Le premier objectif ne doit pas annuler le dernier déplacement de l'arbre : sinon,
        #: toute nouvelle direction ne vaudrait qu'un aller-retour inutile.
        self._avoid = came_from
        self._open = seen & view.maze.walkable
        self._path: list[Position] = []

    def choose(self, state: GameState) -> Action:
        player, path = state.player, self._path
        discovered = self._view.cells_in_sight(state) - self._seen
        self._seen |= discovered
        self._open |= discovered & self._view.maze.walkable
        if path and path[-1] == player.position:
            path.pop()
        if (
            not path or path[-1] not in neighbours(player.position)
            or (discovered and self._must_replan(discovered, state))
        ):
            view = self._view
            exit_ = chosen_exit(state.config, state.entities, player.keys, view.maze.exit)
            path = self._path = plan_path(
                player.position, player.keys, player.max_energy - player.energy, self._seen,
                self._open, state.entities, exit_, view.maze.start, view.size,
                self._rng, self._noise, self._avoid,
            )
            self._avoid = None
        if not path:
            return self._rng.choice(available_actions(state))
        return step_along(player.position, path, state.entities, state.turn)

    def _must_replan(self, discovered: Set[Position], state: GameState) -> bool:
        """Sortie ou élément visible découvert, ou objectif qui n'apprendrait plus rien."""
        goal, entities = self._path[0], state.entities
        if self._view.maze.exit in discovered:
            return True
        if any(type(entities[p]) in _VISIBLE_KINDS for p in discovered if p in entities):
            return True
        return type(entities.get(goal)) not in _VISIBLE_KINDS and not is_frontier(
            goal, self._seen, self._view.size
        )

    def forget_path(self) -> None:
        self._path = []


def _informed_action(state: GameState, view: WorldView, rng: Random) -> Action:
    position = state.player.position
    stop = next(s for s in view.objectives(state) if s != position)
    distances = view.distances_to(stop)
    here = distances.get(position)
    if here is None:
        return rng.choice(available_actions(state))
    return action_towards(
        position, next(p for p in neighbours(position) if distances.get(p) == here - 1)
    )


def run_rollout(
    state: GameState, view: WorldView, seen: set[Position], config: MCTSConfig, rng: Random,
    came_from: Position | None = None,
) -> RolloutResult:
    """Joue sur une COPIE de ``state`` ; s'arrête à la fin de partie ou à ``rollout_depth``.

    ``came_from`` : case quittée par le dernier déplacement de l'arbre, s'il y en a un.
    """
    current = state.copy()
    player, reward_of, gamma = current.player, config.reward, config.discount_factor
    kind, epsilon = config.rollout_policy, config.rollout_epsilon
    if kind == "informed" and state.config.three_doors:
        kind = "heuristic"  # le trajet minimal supposé n'a pas de sens quand un choix ferme les autres
    policy = None
    if kind == "heuristic":
        policy = _HeuristicPolicy(view, set(seen), rng, config.rollout_noise, came_from)
    path, value, discount, steps = [player.position], 0.0, 1.0, 0
    while player.status is GameStatus.RUNNING and steps < config.rollout_depth:
        if kind == "random" or rng.random() < epsilon:
            action = rng.choice(available_actions(current))
        elif policy is not None:
            action = policy.choose(current)
        else:
            action = _informed_action(current, view, rng)
        origin, energy = player.position, player.energy
        events = advance_in_place(current, action, rng)
        value += discount * reward_of(
            RewardContext(
                action, energy, player.energy, player.max_energy, player.turns, player.status, events
            )
        )
        discount *= gamma
        steps += 1
        if player.position != origin:
            path.append(player.position)
        elif policy is not None and action is not Action.WAIT:
            policy.forget_path()  # un obstacle vient d'être découvert
    if player.status is GameStatus.RUNNING:
        value += discount * evaluate_cutoff(current, view, reward_of)
    return RolloutResult(value, player.status, path, steps)
