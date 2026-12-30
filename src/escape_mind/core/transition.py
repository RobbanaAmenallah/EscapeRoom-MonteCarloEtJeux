"""Règles du jeu : l'unique fonction qui fait évoluer un monde.

La vraie partie (``Environment.step``) et les simulations (``simulate_transition``)
passent toutes les deux par ``advance_in_place`` : elles ne peuvent pas diverger.

Ordre de résolution d'une action
--------------------------------
0. Validation : une action invalide ou une partie terminée lève une erreur, sans effet.
1. Le compteur de tours augmente.
2. Déplacement (avec ouverture de porte), inspection ou attente.
3. Collecte de la clé ou du bonus de la case d'arrivée.
4. Piège de la case d'arrivée.
5. Événements dynamiques : ennemis, puis zone dangereuse.
6. Coût énergétique de l'action.
7. Fin de partie : défaite si énergie <= 0, sinon victoire sur la sortie,
   sinon arrêt si la limite de tours est atteinte.
"""

from dataclasses import dataclass
from random import Random

from escape_mind.core.actions import MOVE_DELTAS, Action
from escape_mind.core.enums import DefeatCause, GameStatus
from escape_mind.core.errors import GameOverError, InvalidActionError
from escape_mind.core.events import EventType, GameEvent
from escape_mind.core.game_state import GameState
from escape_mind.core.position import Position, neighbours, square_around
from escape_mind.core.reward import RewardContext, RewardFunction, default_reward
from escape_mind.core.visibility import has_line_of_sight
from escape_mind.entities import (
    Door,
    Enemy,
    EnergyBonus,
    Entity,
    HazardZone,
    HiddenObstacle,
    Key,
    Trap,
)


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Résultat d'une transition hypothétique."""

    state: GameState
    reward: float
    terminated: bool
    truncated: bool
    events: tuple[GameEvent, ...]


def simulate_transition(
    state: GameState,
    action: Action,
    rng: Random,
    reward_fn: RewardFunction = default_reward,
) -> SimulationResult:
    """Applique ``action`` à une copie de ``state``. L'état fourni n'est jamais modifié."""
    new_state = state.copy()
    events = advance_in_place(new_state, action, rng)
    reward = compute_reward(state, new_state, action, events, reward_fn)
    truncated = is_truncated(new_state)
    return SimulationResult(
        new_state, reward, new_state.is_terminal and not truncated, truncated, events
    )


def is_truncated(state: GameState) -> bool:
    """Vrai si la partie s'est arrêtée à cause de la limite de tours."""
    return state.player.defeat_cause is DefeatCause.TURN_LIMIT


def compute_reward(
    before: GameState,
    after: GameState,
    action: Action,
    events: tuple[GameEvent, ...],
    reward_fn: RewardFunction,
) -> float:
    player = after.player
    return reward_fn(
        RewardContext(
            action, before.player.energy, player.energy, player.max_energy,
            player.turns, player.status, events,
        )
    )


def available_actions(state: GameState) -> tuple[Action, ...]:
    """Actions tentables, au sens des connaissances du joueur.

    Un obstacle non révélé n'est PAS exclu : l'agent simulé peut s'y heurter, comme
    dans la vraie partie. Vide si la partie est terminée.
    """
    if state.is_terminal:
        return ()
    player, entities, walkable = state.player, state.entities, state.maze.walkable
    actions = []
    for action, target in zip(MOVE_DELTAS, neighbours(player.position)):
        if target in walkable and not is_known_blocker(entities.get(target), player.keys):
            actions.append(action)
    actions += (Action.INSPECT, Action.WAIT)
    return tuple(actions)


def is_known_blocker(entity: Entity | None, keys: tuple[str, ...]) -> bool:
    """Vrai si le joueur sait déjà que cette entité arrêtera son déplacement."""
    if isinstance(entity, Door):
        return not entity.is_open and not entity.can_open(keys)
    return isinstance(entity, HiddenObstacle) and entity.revealed


def advance_in_place(state: GameState, action: Action, rng: Random) -> tuple[GameEvent, ...]:
    """Applique ``action`` en MODIFIANT ``state`` et renvoie les événements publics.

    À réserver aux états dont on possède la copie, par exemple dans un rollout MCTS
    où copier l'état à chaque pas serait inutile.
    """
    if not isinstance(action, Action):
        raise InvalidActionError(f"Action inconnue : {action!r}")
    player, config = state.player, state.config
    if player.status is not GameStatus.RUNNING:
        raise GameOverError("La partie est terminée : appelez reset() pour recommencer.")

    events: list[GameEvent] = []
    cause: DefeatCause | None = None
    player.turns += 1

    # 2. Déplacement, inspection ou attente
    moved = False
    if action is Action.INSPECT:
        cost = config.inspect_cost
        _inspect(state, events)
    elif action is Action.WAIT:
        cost = config.wait_cost
        events.append(GameEvent(EventType.WAITED, player.position))
    else:
        cost = config.move_cost
        moved = _try_move(state, action, events)

    # 3 et 4. Collecte puis piège : seulement en entrant dans une case
    if moved:
        _collect(state, events)
        if _trigger_trap(state, rng, events) and player.energy <= 0:
            cause = DefeatCause.TRAP

    # 5. Événements dynamiques
    if state.enemies:
        _move_enemies(state, rng, events)
        if cause is None and player.energy <= 0:
            cause = DefeatCause.ENEMY
    _apply_hazard(state, events)
    if cause is None and player.energy <= 0:
        cause = DefeatCause.HAZARD

    # 6. Coût de l'action
    player.energy -= cost
    if cause is None and player.energy <= 0:
        cause = DefeatCause.EXHAUSTION

    # 7. Conditions terminales
    if player.energy <= 0:
        player.energy = 0
        player.status, player.defeat_cause = GameStatus.DEFEAT, cause
        events.append(GameEvent(EventType.DEFEAT, player.position))
    elif player.position == state.maze.exit:
        player.status = GameStatus.VICTORY
        events.append(GameEvent(EventType.VICTORY, player.position))
    elif player.turns >= config.max_turns:
        player.status, player.defeat_cause = GameStatus.DEFEAT, DefeatCause.TURN_LIMIT
        events.append(GameEvent(EventType.TURN_LIMIT, player.position))
    return tuple(events)


def _try_move(state: GameState, action: Action, events: list[GameEvent]) -> bool:
    """Tente un déplacement. Renvoie faux si le passage est bloqué."""
    player = state.player
    d_row, d_col = MOVE_DELTAS[action]
    target = Position(player.position.row + d_row, player.position.col + d_col)

    if target not in state.maze.walkable:  # mur ou bord de la grille
        events.append(GameEvent(EventType.BLOCKED_BY_WALL, target))
        return False

    entity = state.entities.get(target)
    if isinstance(entity, HiddenObstacle):
        if not entity.revealed:
            state.entities[target] = entity.reveal()
            events.append(GameEvent(EventType.OBSTACLE_REVEALED, target))
        events.append(GameEvent(EventType.BLOCKED_BY_OBSTACLE, target))
        return False
    if isinstance(entity, Door) and not entity.is_open:
        if not entity.can_open(player.keys):
            events.append(GameEvent(EventType.BLOCKED_BY_DOOR, target, key_id=entity.key_id))
            return False
        player.keys = player.without_key(entity.key_id)
        state.entities[target] = entity.opened()
        events.append(GameEvent(EventType.DOOR_OPENED, target, key_id=entity.key_id))

    player.position = target
    player.moves += 1
    events.append(GameEvent(EventType.MOVED, target))
    if state.config.three_doors and isinstance(entity, Door):
        _seal_other_doors(state, target, events)
    return True


def _seal_other_doors(state: GameState, chosen: Position, events: list[GameEvent]) -> None:
    """Mode « Trois portes » : franchir une porte condamne définitivement les autres."""
    for position, entity in list(state.entities.items()):
        if isinstance(entity, Door) and position != chosen and not entity.sealed:
            state.entities[position] = entity.condemned()
            events.append(GameEvent(EventType.DOOR_SEALED, position, key_id=entity.key_id))


def _inspect(state: GameState, events: list[GameEvent]) -> None:
    """Révèle les pièges et obstacles en vue dans le rayon d'inspection."""
    origin = state.player.position
    events.append(GameEvent(EventType.INSPECTED, origin))
    for position in square_around(origin, state.config.inspect_radius):
        entity = state.entities.get(position)
        # La ligne de vue, plus coûteuse, n'est calculée que pour un élément caché.
        if (
            isinstance(entity, (Trap, HiddenObstacle))
            and not entity.revealed
            and has_line_of_sight(state, origin, position)
        ):
            state.entities[position] = entity.reveal()
            is_trap = isinstance(entity, Trap)
            event_type = EventType.TRAP_REVEALED if is_trap else EventType.OBSTACLE_REVEALED
            events.append(GameEvent(event_type, position))


def _collect(state: GameState, events: list[GameEvent]) -> None:
    player = state.player
    entity = state.entities.get(player.position)
    if isinstance(entity, Key):
        player.keys += (entity.key_id,)
        events.append(GameEvent(EventType.KEY_COLLECTED, player.position, key_id=entity.key_id))
        del state.entities[player.position]
    elif isinstance(entity, EnergyBonus):
        gained = player.restore(entity.amount)
        events.append(GameEvent(EventType.BONUS_COLLECTED, player.position, gained))
        del state.entities[player.position]


def _trigger_trap(state: GameState, rng: Random, events: list[GameEvent]) -> bool:
    """Déclenche le piège de la case. Un piège qui rate reste caché et silencieux."""
    player = state.player
    trap = state.entities.get(player.position)
    if not isinstance(trap, Trap) or not trap.active:
        return False
    if trap.probability < 1.0 and rng.random() >= trap.probability:
        return False
    player.energy -= trap.damage
    player.traps_triggered += 1
    state.entities[player.position] = trap.triggered()
    events.append(GameEvent(EventType.TRAP_TRIGGERED, player.position, trap.damage))
    return True


def _apply_hazard(state: GameState, events: list[GameEvent]) -> None:
    player = state.player
    zone = state.entities.get(player.position)
    if isinstance(zone, HazardZone) and zone.is_active(player.turns):
        player.energy -= zone.damage
        events.append(GameEvent(EventType.HAZARD_DAMAGE, player.position, zone.damage))


def _move_enemies(state: GameState, rng: Random, events: list[GameEvent]) -> None:
    """Chaque ennemi, dans l'ordre : étourdi il attend ; sinon il frappe ou avance d'une case.

    Il se rapproche du joueur s'il le voit à ``enemy_vision`` cases ou moins, et se
    déplace au hasard dans le cas contraire. Après un contact, il est étourdi.
    """
    player, config = state.player, state.config
    enemies = list(state.enemies)
    for index, enemy in enumerate(enemies):
        if enemy.cooldown > 0:
            enemies[index] = Enemy(enemy.enemy_id, enemy.position, enemy.cooldown - 1)
            continue
        position = enemy.position
        if position != player.position:
            position = _next_enemy_position(state, enemies, position, rng)
        cooldown = 0
        if position == player.position:
            player.energy -= config.enemy_damage
            cooldown = config.enemy_cooldown
            events.append(GameEvent(EventType.ENEMY_CONTACT, position, config.enemy_damage))
        enemies[index] = Enemy(enemy.enemy_id, position, cooldown)
    state.enemies = tuple(enemies)


def _next_enemy_position(
    state: GameState, enemies: list[Enemy], origin: Position, rng: Random
) -> Position:
    occupied = [other.position for other in enemies]
    options = []
    for cell in neighbours(origin):
        if cell not in state.maze.walkable or cell in occupied:
            continue
        entity = state.entities.get(cell)
        closed_door = isinstance(entity, Door) and not entity.is_open
        if not closed_door and not isinstance(entity, HiddenObstacle):
            options.append(cell)
    if not options:
        return origin
    target = state.player.position
    if origin.manhattan(target) <= state.config.enemy_vision and has_line_of_sight(
        state, origin, target
    ):
        return min(options, key=target.manhattan)
    return rng.choice(options)
