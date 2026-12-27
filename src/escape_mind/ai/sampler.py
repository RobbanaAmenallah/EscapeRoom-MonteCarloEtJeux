"""Tirage aléatoire d'UN monde complet compatible avec les connaissances de l'agent.

Le tirage suit les étapes du générateur public (``generation/maze_generator.py``), mais en
partant de ce qui est déjà connu :

1. compléter les passages connus en un labyrinthe parfait (Recursive Backtracking) ;
2. choisir une sortie lointaine, si elle n'a pas encore été vue ;
3. placer les portes manquantes sur le chemin principal ;
4. percer les passages supplémentaires restants ;
5. cacher les clés manquantes avant leur porte ;
6. répartir obstacles, bonus, pièges et zones restants, puis les ennemis.

La loi obtenue est une APPROXIMATION de la loi exacte des mondes sachant les observations :
voir ``docs/DETERMINIZATION.md``. Aucune donnée de la vraie partie n'est utilisée.
"""

from collections import deque
from collections.abc import Collection, Iterable
from functools import lru_cache
from itertools import combinations
from random import Random

from escape_mind.ai.belief_state import BeliefState, Certainty
from escape_mind.config import KEY_IDS
from escape_mind.core.enums import Terrain, TrapKind
from escape_mind.core.events import EventType
from escape_mind.core.game_state import GameState
from escape_mind.core.hypothetical import build_hypothetical_state
from escape_mind.core.maze import Maze
from escape_mind.core.position import Position, neighbours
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
from escape_mind.generation.maze_generator import (
    DEAD_END_KEY_CHANCE,
    FAR_EXIT_RATIO,
    MIN_ENEMY_DISTANCE,
)

#: Longueur maximale de la marche aléatoire simulant les déplacements d'un ennemi non vu.
MAX_ENEMY_WALK = 40


class SamplingFailure(Exception):
    """Ce tirage n'aboutit pas ; un autre peut réussir."""


class InconsistentBelief(Exception):
    """Les connaissances contredisent les règles publiques : aucun tirage ne peut réussir."""


@lru_cache(maxsize=32)
def _room_links(rows: int, cols: int) -> dict[Position, tuple[tuple[Position, Position], ...]]:
    """Pour chaque salle (impair, impair) : ses couples (passage, salle voisine)."""
    links = {}
    for row in range(1, rows, 2):
        for col in range(1, cols, 2):
            room = Position(row, col)
            links[room] = tuple(
                (room.shifted(dr, dc), room.shifted(2 * dr, 2 * dc))
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                if 0 < row + 2 * dr < rows and 0 < col + 2 * dc < cols
            )
    return links


class WorldSampler:
    """Prépare une fois les contraintes, puis tire autant de mondes que demandé."""

    def __init__(self, belief: BeliefState) -> None:
        observation = belief.observation
        if observation is None:
            raise InconsistentBelief("aucune observation reçue")
        self._belief, self._observation, self._rules = belief, observation, observation.rules
        self._links = _room_links(observation.rows, observation.cols)
        self._entities = belief.known_entities()
        self._read_terrain()
        self._read_doors_and_keys()
        self._count_remaining()

    # --- Préparation : contraintes certaines -----------------------------------

    def _read_terrain(self) -> None:
        observation = self._observation
        starts = observation.find_terrain(Terrain.START)
        if len(starts) != 1:
            raise InconsistentBelief("le départ doit être connu")
        self._start = starts[0]
        exits = observation.find_terrain(Terrain.EXIT)
        self._exit = exits[0] if exits else None

        self._seen: set[Position] = set()
        self._open: set[Position] = set()  # passages connus et praticables
        self._unknown: set[Position] = set()  # passages jamais vus
        self._visible_walls = 0
        for position in self._belief.get_known_cells():
            self._seen.add(position)
            is_wall = observation.tile_at(position).terrain is Terrain.WALL
            is_room = position.row % 2 == 1 and position.col % 2 == 1
            is_pillar = position.row % 2 == 0 and position.col % 2 == 0
            if (is_room and is_wall) or (is_pillar and not is_wall):
                raise InconsistentBelief(f"la case {position} contredit la structure publique")
            if not is_room and not is_wall:
                self._open.add(position)
        for links in self._links.values():
            self._unknown.update(passage for passage, _ in links if passage not in self._seen)

        # Chaque passage connu en trop par rapport à un arbre ferme une boucle.
        parent = {room: room for room in self._links}

        def root(room: Position) -> Position:
            while parent[room] != room:
                room = parent[room]
            return room

        self._known_loops = 0
        for room, links in self._links.items():
            for passage, other in links:
                if passage in self._open and room < other:
                    a, b = root(room), root(other)
                    if a == b:
                        self._known_loops += 1
                    parent[a] = b

    def _read_doors_and_keys(self) -> None:
        self._doors = {p: e for p, e in self._entities.items() if isinstance(e, Door)}
        self._key_cells = {e.key_id: p for p, e in self._entities.items() if isinstance(e, Key)}
        self._key_cells.update(self._belief.collected_keys)
        known_colors = (
            {door.key_id for door in self._doors.values()}
            | set(self._key_cells) | set(self._observation.keys)
        )
        if len(known_colors) > self._rules.num_doors:
            raise InconsistentBelief("plus de clés et de portes que ne l'autorisent les règles")
        self._known_colors = known_colors

    def _count_remaining(self) -> None:
        """Quantités exactes des règles, moins ce qui a déjà été découvert."""
        rules, found = self._rules, list(self._entities.values())
        kinds = [e.kind for e in found if isinstance(e, Trap)]
        self._remaining = {
            "obstacles": rules.num_hidden_obstacles
            - sum(isinstance(e, HiddenObstacle) for e in found),
            "bonuses": rules.num_energy_bonuses - self._belief.bonuses_collected
            - sum(isinstance(e, EnergyBonus) for e in found),
            "hazards": rules.num_hazard_zones - sum(isinstance(e, HazardZone) for e in found),
            TrapKind.ENERGY: rules.num_energy_traps - kinds.count(TrapKind.ENERGY),
            TrapKind.PROBABILISTIC: rules.num_probabilistic_traps
            - kinds.count(TrapKind.PROBABILISTIC),
            TrapKind.SINGLE_USE: rules.num_single_use_traps - kinds.count(TrapKind.SINGLE_USE),
        }
        for name, count in self._remaining.items():
            if count < 0:
                raise InconsistentBelief(f"trop d'éléments découverts : {name}")

    # --- Tirage ----------------------------------------------------------------

    def sample(self, rng: Random, strict: bool = True) -> tuple[GameState, GameState]:
        """Renvoie ``(monde actuel, même monde au début de la partie)``.

        ``strict=False`` relâche deux règles difficiles à respecter quand la carte connue
        contient des boucles : l'éloignement de la sortie et l'espacement des portes. Les
        observations, elles, sont toujours respectées.
        """
        tree = self._complete_tree(rng)
        distances, came_from = self._walk_tree(tree)
        exit_ = self._choose_exit(distances, came_from, rng, strict)
        doors = self._place_doors(self._passages_to(exit_, came_from), rng, strict)
        region = self._number_regions(tree, doors)
        floor = self._add_extra_passages(tree, region, rng)

        entities = dict(self._entities)
        self._color_doors(doors, region, entities, rng)
        key_cells = self._place_keys(doors, region, floor, exit_, entities, rng)
        self._place_obstacles(floor, exit_, doors, key_cells, entities, rng)
        if strict:
            self._check_route_length([*_stops(doors, entities, key_cells), exit_], floor, entities)
        self._place_bonuses(floor, exit_, entities, rng)
        self._place_dangers(floor, exit_, entities, rng)

        maze = Maze.from_floor(
            self._observation.rows, self._observation.cols, floor, self._start, exit_
        )
        world = build_hypothetical_state(self._observation, maze, entities)
        world.enemies = self._place_enemies(world, rng)
        return world, self._rewind(world, key_cells)

    def carry_over(self, world: GameState, rng: Random) -> GameState | None:
        """Réactualise un monde imaginé à un tour précédent, ou ``None`` s'il est réfuté.

        Garder les hypothèses non réfutées revient à un tirage par rejet. Cela évite aussi de
        changer d'avis à chaque tour à cause du seul renouvellement des mondes.
        """
        entities = dict(world.entities)
        for position in self._seen:
            tile = self._observation.tile_at(position)
            if world.maze.terrain[position.row][position.col] is not tile.terrain:
                return None
            supposed = entities.get(position)
            if tile.entity is not None:
                if supposed is None or not _same_object(supposed, tile.entity):
                    return None
                entities[position] = tile.entity
            elif supposed is not None:
                if isinstance(supposed, (Key, EnergyBonus)) and tile.visited:
                    del entities[position]  # ramassé
                elif not self._may_hide(position, supposed, rng):
                    return None
        updated = build_hypothetical_state(self._observation, world.maze, entities)
        try:
            updated.enemies = self._place_enemies(updated, rng)
        except SamplingFailure:
            return None
        return updated

    def _may_hide(self, position: Position, entity: Entity, rng: Random) -> bool:
        """L'élément supposé peut-il encore être caché dans cette case déjà vue ?"""
        certainty = self._belief.certainty(position)
        if isinstance(entity, HiddenObstacle):
            return certainty is Certainty.MAY_HIDE_ANYTHING
        if not isinstance(entity, Trap) or certainty is Certainty.CERTAIN:
            return False
        just_entered = position == self._observation.position and any(
            event.type is EventType.MOVED for event in self._observation.events
        )
        if entity.kind is TrapKind.PROBABILISTIC:
            # Une entrée sans dommage réfute l'hypothèse avec la probabilité de déclenchement.
            return not just_entered or rng.random() >= entity.probability
        return certainty is Certainty.MAY_HIDE_ANYTHING

    def _complete_tree(self, rng: Random) -> dict[Position, list[tuple[Position, Position]]]:
        """Recursive Backtracking où chaque zone déjà connue est parcourue d'un seul bloc."""
        tree: dict[Position, list[tuple[Position, Position]]] = {}
        stack: list[Position] = []

        def enter(room: Position) -> None:
            """Visite la salle et toutes celles qui lui sont reliées par des passages connus."""
            tree[room] = []
            pending = [room]
            while pending:
                current = pending[-1]
                options = [
                    link for link in self._links[current]
                    if link[0] in self._open and link[1] not in tree
                ]
                if not options:
                    stack.append(pending.pop())
                    continue
                passage, other = rng.choice(options)
                self._connect(tree, current, passage, other)
                pending.append(other)

        enter(rng.choice(list(self._links)))
        while stack:
            room = stack[-1]
            options = [
                link for link in self._links[room]
                if link[0] in self._unknown and link[1] not in tree
            ]
            if not options:
                stack.pop()
                continue
            passage, other = rng.choice(options)
            enter(other)
            tree[room].append((passage, other))
            tree[other].append((passage, room))
        if len(tree) != len(self._links):
            raise InconsistentBelief("des salles sont isolées par des murs connus")
        return tree

    @staticmethod
    def _connect(tree, room: Position, passage: Position, other: Position) -> None:
        tree[room].append((passage, other))
        tree[other] = [(passage, room)]

    def _walk_tree(self, tree):
        """Distance au départ et salle précédente de chaque salle."""
        distances = {self._start: 0}
        came_from: dict[Position, tuple[Position, Position]] = {}
        queue = deque([self._start])
        while queue:
            room = queue.popleft()
            for passage, other in tree[room]:
                if other not in distances:
                    distances[other] = distances[room] + 1
                    came_from[other] = (passage, room)
                    queue.append(other)
        return distances, came_from

    def _passages_to(self, room: Position, came_from) -> list[Position]:
        """Passages du chemin principal, du départ vers ``room``."""
        passages = []
        while room != self._start:
            passage, room = came_from[room]
            passages.append(passage)
        return passages[::-1]

    def _choose_exit(self, distances, came_from, rng: Random, strict: bool) -> Position:
        rooms = sorted((r for r in distances if r != self._start), key=lambda r: (-distances[r], r))
        farthest = rooms[: max(1, int(len(rooms) * FAR_EXIT_RATIO))]
        if self._exit is not None:
            if strict and self._exit not in farthest:
                raise SamplingFailure("sortie connue trop proche du départ")
            candidates = [self._exit]
        else:
            candidates = [r for r in (farthest if strict else rooms) if r not in self._seen]
        # Toutes les portes sont obligatoires : la sortie est derrière celles déjà connues.
        doors = self._doors.keys()
        candidates = [r for r in candidates if doors <= set(self._passages_to(r, came_from))]
        if not candidates:
            raise SamplingFailure("aucune sortie possible derrière les portes connues")
        if not strict:
            candidates = candidates[: max(1, int(len(candidates) * FAR_EXIT_RATIO))]
        return rng.choice(candidates)

    def _place_doors(self, passages: list[Position], rng: Random, strict: bool) -> list[Position]:
        """Portes connues et supposées, dans l'ordre où on les rencontre."""
        count = self._rules.num_doors
        if count == 0:
            return []
        known = sorted(passages.index(door) for door in self._doors)
        if not strict:
            free = [i for i, p in enumerate(passages) if i > 0 and p in self._unknown]
            if len(free) < count - len(known):
                raise SamplingFailure("pas assez de place pour les portes")
            chosen = known + rng.sample(free, count - len(known))
            return [passages[i] for i in sorted(chosen)]

        # Porte n : autour de la fraction n / (nombre de portes + 1) du chemin principal.
        segment = len(passages) / (count + 1)
        windows = [
            range(max(1, int((n + 0.6) * segment)), min(len(passages), int((n + 1.4) * segment) + 1))
            for n in range(count)
        ]
        matches = [
            slots for slots in combinations(range(count), len(known))
            if all(index in windows[slot] for slot, index in zip(slots, known))
        ]
        if segment < 2 or not matches:
            raise SamplingFailure("espacement des portes non respecté")
        placed = dict(zip(rng.choice(matches), known))
        for slot in range(count):
            if slot not in placed:
                free = [i for i in windows[slot] if passages[i] in self._unknown]
                free = [i for i in free if i not in placed.values()]
                if not free:
                    raise SamplingFailure("espacement des portes non respecté")
                placed[slot] = rng.choice(free)
        return [passages[i] for i in sorted(placed.values())]

    def _number_regions(self, tree, doors: list[Position]) -> dict[Position, int]:
        """Région de chaque salle : nombre de portes franchies depuis le départ."""
        region = {self._start: 0}
        queue = deque([self._start])
        while queue:
            room = queue.popleft()
            for passage, other in tree[room]:
                if other not in region:
                    region[other] = region[room] + (passage in doors)
                    queue.append(other)
        return region

    def _add_extra_passages(self, tree, region: dict[Position, int], rng: Random) -> set[Position]:
        """Ouvre les boucles restantes et complète ``region`` avec les passages."""
        opened = {passage for links in tree.values() for passage, _ in links} | self._open
        candidates = sorted(
            passage
            for room, links in self._links.items()
            for passage, other in links
            if room < other and passage in self._unknown and passage not in opened
            and region[room] == region[other]
        )
        missing = max(0, self._rules.extra_passages - self._known_loops)
        opened.update(rng.sample(candidates, min(missing, len(candidates))))
        for room, links in self._links.items():
            for passage, other in links:
                if passage in opened:
                    # Le passage d'une porte est attribué à la région qui la précède.
                    region[passage] = min(region[room], region[other])
        return opened | set(self._links)

    def _color_doors(self, doors, region, entities, rng: Random) -> None:
        """La clé d'une porte se trouve toujours dans la région qui la précède."""
        colors: list[str | None] = [
            self._doors[p].key_id if p in self._doors else None for p in doors
        ]
        for color, cell in self._key_cells.items():
            slot = region.get(cell, len(doors))
            if slot >= len(doors) or colors[slot] not in (None, color):
                raise SamplingFailure("clé connue hors de la région de sa porte")
            if color in colors and colors.index(color) != slot:
                raise SamplingFailure("clé connue hors de la région de sa porte")
            colors[slot] = color
        missing = [c for c in sorted(self._known_colors) if c not in colors]
        others = [c for c in KEY_IDS if c not in self._known_colors]
        free_slots = colors.count(None)
        if len(missing) > free_slots:
            raise SamplingFailure("trop de couleurs de clés")
        missing += rng.sample(others, free_slots - len(missing))
        rng.shuffle(missing)
        for door, color in zip(doors, colors):
            if door not in self._doors:
                entities[door] = Door(color or missing.pop())

    def _place_keys(self, doors, region, floor, exit_, entities, rng: Random) -> dict[str, Position]:
        """Position initiale de chaque clé, connue ou supposée."""
        cells = dict(self._key_cells)
        for index, door in enumerate(doors):
            color, is_open = entities[door].key_id, entities[door].is_open
            if color in cells or is_open or color in self._observation.keys:
                continue
            free = sorted(
                p for p in floor
                if region[p] == index and p not in entities and p not in (self._start, exit_)
            )
            dead_ends = {p for p in free if _degree(floor, p) == 1}
            # Une clé se voit : si on l'ignore, c'est que sa case n'a jamais été vue.
            unseen = [p for p in free if p not in self._seen]
            if not unseen:
                raise SamplingFailure("aucune case inconnue pour une clé")
            chance = DEAD_END_KEY_CHANCE if dead_ends else 0.0
            weights = [
                (1 - chance) / len(free) + (chance / len(dead_ends) if p in dead_ends else 0.0)
                for p in unseen
            ]
            cells[color] = rng.choices(unseen, weights)[0]
            entities[cells[color]] = Key(color)
        return cells

    def _place_obstacles(self, floor, exit_, doors, key_cells, entities, rng: Random) -> None:
        """Passages non traversés ni inspectés, sans jamais isoler un élément essentiel."""
        missing = self._remaining["obstacles"]
        if missing == 0:
            return
        essential = {exit_, *doors, *key_cells.values()}
        blocked = {p for p, e in entities.items() if isinstance(e, HiddenObstacle)}
        candidates = sorted(
            p for p in floor
            if p.row % 2 != p.col % 2 and p not in entities and p not in key_cells.values()
            and p not in neighbours(self._start) and self._may_hide_obstacle(p)
        )
        rng.shuffle(candidates)
        for position in candidates:
            if missing == 0:
                return
            if essential <= _reachable(floor, self._start, blocked | {position}):
                blocked.add(position)
                entities[position] = HiddenObstacle()
                missing -= 1
        if missing:
            raise SamplingFailure("pas assez de place pour les obstacles cachés")

    def _check_route_length(self, stops: list[Position], floor, entities) -> None:
        """Écarte tôt un trajet déjà trop long sans aucun danger : le contrôle final est lent."""
        blocked = {p for p, e in entities.items() if isinstance(e, HiddenObstacle)}
        limit = self._rules.initial_energy * self._rules.max_path_cost_ratio
        position, length = self._start, 0
        for stop in stops:
            length += _distance(floor, position, stop, blocked) * self._rules.move_cost
            position = stop
            if length > limit:
                raise SamplingFailure("trajet initial trop long")

    def _place_bonuses(self, floor, exit_, entities, rng: Random) -> None:
        """Visibles, donc seulement dans l'inconnu ; de préférence dans un cul-de-sac."""
        free = sorted(p for p in floor - self._seen if p not in entities and p != exit_)
        rng.shuffle(free)
        free.sort(key=lambda p: _degree(floor, p) == 1)
        if len(free) < self._remaining["bonuses"]:
            if self._belief.history_is_complete:
                raise SamplingFailure("pas assez de cases inconnues pour les bonus")
            self._remaining["bonuses"] = len(free)  # des bonus ont pu être ramassés sans nous
        for _ in range(self._remaining["bonuses"]):
            entities[free.pop()] = EnergyBonus(self._rules.bonus_energy)

    def _place_dangers(self, floor, exit_, entities, rng: Random) -> None:
        """Du plus contraint au moins contraint, ce qui préserve un tirage uniforme.

        Les ensembles de cases possibles sont emboîtés : zones (jamais vues), pièges
        certains (jamais traversées), pièges probabilistes (jamais inspectées).
        """
        rules, remaining = self._rules, self._remaining
        cells = sorted(
            p for p in floor
            if p not in entities and p not in (self._start, exit_)
            and p not in neighbours(self._start)
            and self._belief.certainty(p) is not Certainty.CERTAIN
        )

        def draw(candidates: list[Position], count: int) -> list[Position]:
            if len(candidates) < count:
                raise SamplingFailure("pas assez de place pour les dangers")
            chosen = rng.sample(candidates, count)
            cells[:] = [p for p in cells if p not in chosen]
            return chosen

        for p in draw([p for p in cells if p not in self._seen], remaining["hazards"]):
            phase = rng.randrange(rules.hazard_period)
            entities[p] = HazardZone(
                rules.hazard_damage, rules.hazard_period, rules.hazard_active_turns, phase
            )

        def never_entered() -> list[Position]:
            return [p for p in cells if self._belief.certainty(p) is not Certainty.MAY_HIDE_TRAP]

        for p in draw(never_entered(), remaining[TrapKind.ENERGY]):
            entities[p] = Trap(TrapKind.ENERGY, rules.energy_trap_damage)
        for p in draw(never_entered(), remaining[TrapKind.SINGLE_USE]):
            entities[p] = Trap(TrapKind.SINGLE_USE, rules.single_use_trap_damage, single_use=True)

        # Avoir traversé n fois une case sans dommage rend un piège (1 - p)^n fois moins probable.
        survival = 1.0 - rules.probabilistic_trap_chance
        for _ in range(remaining[TrapKind.PROBABILISTIC]):
            weights = [survival ** self._entries(p) for p in cells]
            if not sum(weights):
                raise SamplingFailure("pas assez de place pour les dangers")
            position = rng.choices(cells, weights)[0]
            cells.remove(position)
            entities[position] = Trap(
                TrapKind.PROBABILISTIC, rules.probabilistic_trap_damage,
                probability=rules.probabilistic_trap_chance,
            )

    def _entries(self, position: Position) -> int:
        entries = self._belief.silent_entries[position]
        if not entries and self._belief.certainty(position) is Certainty.MAY_HIDE_TRAP:
            return 1  # traversée pendant un tour que l'agent n'a pas observé
        return entries

    def _may_hide_obstacle(self, position: Position) -> bool:
        certainty = self._belief.certainty(position)
        return certainty in (Certainty.UNKNOWN, Certainty.MAY_HIDE_ANYTHING)

    def _place_enemies(self, world: GameState, rng: Random) -> tuple[Enemy, ...]:
        """Ennemis visibles à l'identique ; les autres après une marche aléatoire supposée."""
        observation = self._observation
        visible = {s.enemy.enemy_id: s.enemy for s in observation.enemies if s.visible}
        in_sight = {
            p for p in self._seen if observation.tile_at(p).last_seen_turn == observation.turn
        }
        closed = {
            p for p, e in world.entities.items()
            if isinstance(e, HiddenObstacle) or (isinstance(e, Door) and not e.is_open)
        }
        free = world.maze.walkable - closed
        enemies: list[Enemy] = []
        for enemy_id in range(self._rules.num_enemies):
            if enemy_id in visible:
                enemies.append(visible[enemy_id])
                continue
            sighting = self._belief.enemy_sightings.get(enemy_id)
            if sighting is not None:
                origin, age = sighting.enemy.position, observation.turn - sighting.turn
                cooldown = max(0, sighting.enemy.cooldown - age)
                age = max(0, age - sighting.enemy.cooldown)
            else:
                starts = sorted(p for p in free if p.manhattan(self._start) >= MIN_ENEMY_DISTANCE)
                if not starts:
                    raise SamplingFailure("aucune place pour un ennemi")
                origin, age, cooldown = rng.choice(starts), observation.turn, 0
            taken = in_sight | {enemy.position for enemy in enemies}
            position = _random_walk(origin, min(age, MAX_ENEMY_WALK), free, taken, rng)
            enemies.append(Enemy(enemy_id, position, cooldown))
        return tuple(enemies)

    def _rewind(self, world: GameState, key_cells: dict[str, Position]) -> GameState:
        """Le même monde au tour 0, pour vérifier que le générateur aurait pu le produire."""
        entities = dict(world.entities)
        for position, entity in world.entities.items():
            if isinstance(entity, Door):
                entities[position] = Door(entity.key_id)
            elif isinstance(entity, Trap) and not entity.active:
                entities[position] = Trap(
                    entity.kind, entity.damage, entity.probability, entity.single_use
                )
        doors = [e.key_id for e in entities.values() if isinstance(e, Door)]
        for color, cell in key_cells.items():
            entities[cell] = Key(color)
        initial = GameState.initial(world.maze, world.config, entities)
        # Clés ramassées à un endroit que l'agent n'a pas observé (historique incomplet).
        initial.player.keys = tuple(color for color in doors if color not in key_cells)
        return initial


def _same_object(supposed: Entity, observed: Entity) -> bool:
    """Même élément, sans tenir compte de ce qui change au cours de la partie."""
    if type(supposed) is not type(observed):
        return False
    if isinstance(supposed, Trap):
        return supposed.kind is observed.kind
    if isinstance(supposed, (Door, Key)):
        return supposed.key_id == observed.key_id
    return isinstance(supposed, (HiddenObstacle, EnergyBonus)) or supposed == observed


# --- Outils --------------------------------------------------------------------


def _degree(floor: Collection[Position], position: Position) -> int:
    return sum(cell in floor for cell in neighbours(position))


def _reachable(
    floor: Collection[Position], origin: Position, blocked: Iterable[Position]
) -> set[Position]:
    seen, stack = {origin, *blocked}, [origin]
    while stack:
        for cell in neighbours(stack.pop()):
            if cell in floor and cell not in seen:
                seen.add(cell)
                stack.append(cell)
    return seen.difference(blocked)


def _stops(doors, entities, key_cells) -> list[Position]:
    """Chaque clé puis sa porte, dans l'ordre du parcours."""
    stops = []
    for door in doors:
        color = entities[door].key_id
        stops += [key_cells[color], door] if color in key_cells else [door]
    return stops


def _distance(
    floor: Collection[Position], origin: Position, target: Position, blocked: Collection[Position]
) -> int:
    seen, level, distance = {origin, *blocked}, [origin], 0
    while level:
        if target in level:
            return distance
        following = []
        for cell in level:
            for other in neighbours(cell):
                if other in floor and other not in seen:
                    seen.add(other)
                    following.append(other)
        level, distance = following, distance + 1
    raise SamplingFailure("élément essentiel isolé")


def _random_walk(
    origin: Position, steps: int, free: Collection[Position], excluded: Collection[Position],
    rng: Random,
) -> Position:
    """Case finale d'une marche au hasard. L'ennemi n'est pas en vue : il est donc ailleurs."""
    for _ in range(10):
        position = origin
        for _ in range(steps):
            options = [cell for cell in neighbours(position) if cell in free]
            if options:
                position = rng.choice(options)
        if position not in excluded:
            return position
    hidden = [p for p in free if p not in excluded]
    if not hidden:
        raise SamplingFailure("aucune place pour un ennemi")
    nearest = min(p.manhattan(origin) for p in hidden)
    return rng.choice(sorted(p for p in hidden if p.manhattan(origin) <= nearest + 1))
