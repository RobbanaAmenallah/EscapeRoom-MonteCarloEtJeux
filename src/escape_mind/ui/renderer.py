"""Affichage du labyrinthe à partir d'une observation, et uniquement d'elle."""

from dataclasses import dataclass
from math import cos, pi, sin
from random import Random

import pygame

from escape_mind.core.enums import Terrain, Visibility
from escape_mind.core.events import EventType, GameEvent
from escape_mind.core.observation import Observation, TileObservation
from escape_mind.core.position import Position
from escape_mind.entities import Door, EnergyBonus, HazardZone, Key
from escape_mind.generation.three_doors import DOOR_LETTERS
from escape_mind.ui import sprites, theme

MOVE_DURATION = 0.13
FOG_SPEED = 5.0
#: Opacité du brouillard selon le niveau de connaissance de la case.
FOG_LEVELS = {Visibility.VISIBLE: 0.0, Visibility.REMEMBERED: 0.42, Visibility.UNKNOWN: 1.0}


@dataclass
class _FloatingText:
    text: str
    color: theme.Color
    position: Position
    age: float = 0.0


@dataclass
class _Particle:
    row: float
    col: float
    speed_row: float
    speed_col: float
    color: theme.Color
    life: float = 0.7
    age: float = 0.0


class MazeRenderer:
    """Dessine la grille. Les animations sont décoratives : elles ne changent pas le jeu."""

    def __init__(self, observation: Observation) -> None:
        self._observation = observation
        self._previous = observation
        self._time = 0.0
        self._move_time = MOVE_DURATION
        self._fog = [[1.0] * observation.cols for _ in range(observation.rows)]
        self._texts: list[_FloatingText] = []
        self._particles: list[_Particle] = []
        self._ring_age: float | None = None
        self._flash = 0.0
        self._bump: tuple[int, int] | None = None
        self._rng = Random()  # effets visuels seulement
        self._ground: pygame.Surface | None = None
        self._ground_key: tuple | None = None
        self.tile_size = 0
        self.origin = (0, 0)

    # --- Mise à jour ---------------------------------------------------------

    def set_observation(self, observation: Observation) -> None:
        """Enregistre la nouvelle observation et lance les animations correspondantes."""
        self._previous, self._observation = self._observation, observation
        self._move_time = 0.0
        self._bump = None
        for event in observation.events:
            self._start_effect(event)

    def _start_effect(self, event: GameEvent) -> None:
        here = self._observation.position
        if event.type in (EventType.TRAP_TRIGGERED, EventType.HAZARD_DAMAGE, EventType.ENEMY_CONTACT):
            self._texts.append(_FloatingText(f"-{event.amount}", theme.RED, here))
            self._burst(here, theme.RED)
            self._flash = 1.0
        elif event.type is EventType.BONUS_COLLECTED:
            self._texts.append(_FloatingText(f"+{event.amount}", theme.GREEN, here))
            self._burst(here, theme.GREEN)
        elif event.type in (EventType.KEY_COLLECTED, EventType.DOOR_OPENED):
            self._burst(event.position, theme.KEY_COLORS[event.key_id])
        elif event.type is EventType.INSPECTED:
            self._ring_age = 0.0
        elif event.type in (
            EventType.BLOCKED_BY_WALL, EventType.BLOCKED_BY_DOOR, EventType.BLOCKED_BY_OBSTACLE
        ):
            self._bump = (event.position.row - here.row, event.position.col - here.col)

    def _burst(self, position: Position, color: theme.Color) -> None:
        for _ in range(14):
            angle, speed = self._rng.uniform(0, 2 * pi), self._rng.uniform(0.6, 2.2)
            self._particles.append(
                _Particle(position.row + 0.5, position.col + 0.5,
                          speed * sin(angle), speed * cos(angle), color)
            )

    def update(self, dt: float) -> None:
        self._time += dt
        self._move_time = min(MOVE_DURATION, self._move_time + dt)
        self._flash = max(0.0, self._flash - 2.5 * dt)
        if self._ring_age is not None:
            self._ring_age = self._ring_age + dt if self._ring_age < 0.6 else None
        for item in (*self._texts, *self._particles):
            item.age += dt
        self._texts = [text for text in self._texts if text.age < 1.0]
        self._particles = [p for p in self._particles if p.age < p.life]
        for particle in self._particles:
            particle.row += particle.speed_row * dt
            particle.col += particle.speed_col * dt
        step = FOG_SPEED * dt
        for fog_row, tiles in zip(self._fog, self._observation.tiles):
            for col, tile in enumerate(tiles):
                target = FOG_LEVELS[tile.visibility]
                difference = target - fog_row[col]
                fog_row[col] += max(-step, min(step, difference))

    # --- Dessin --------------------------------------------------------------

    def draw(self, surface: pygame.Surface, area: pygame.Rect) -> None:
        observation = self._observation
        size = max(8, min(area.width // observation.cols, area.height // observation.rows))
        width, height = size * observation.cols, size * observation.rows
        self.tile_size = size
        self.origin = (area.centerx - width // 2, area.centery - height // 2)
        board = self._ground_layer().copy()

        player_center = self._to_board(*self._player_position())
        flicker = 1.0 + 0.03 * sin(self._time * 7.0) + 0.02 * sin(self._time * 11.3)
        reach = size * (2 * observation.rules.vision_radius + 3) * flicker
        theme.draw_glow(board, player_center, reach, (255, 196, 120), 72)

        self._hide_unknown_tiles(board)
        self._draw_animated_tiles(board)
        self._draw_enemies(board)
        self._draw_fog(board)
        theme.draw_glow(board, player_center, size * 2.2, theme.VIOLET, 96)
        sprite = sprites.player(size)
        board.blit(sprite, sprite.get_rect(center=player_center))
        self._draw_effects(board, player_center)

        surface.blit(board, self.origin)
        frame = pygame.Rect(self.origin, (width, height)).inflate(6, 6)
        border = theme.mix(theme.BORDER, theme.RED, self._flash)
        pygame.draw.rect(surface, border, frame, width=2, border_radius=6)

    @property
    def player_cell(self) -> Position:
        return self._observation.position

    def cell_center(self, position: Position) -> tuple[int, int]:
        """Centre d'une case en pixels de la fenêtre (utilisé par la couche IA)."""
        x, y = self._to_board(position.row, position.col)
        return self.origin[0] + x, self.origin[1] + y

    def _to_board(self, row: float, col: float) -> tuple[int, int]:
        size = self.tile_size
        return round((col + 0.5) * size), round((row + 0.5) * size)

    def _progress(self) -> float:
        t = self._move_time / MOVE_DURATION
        return t * t * (3 - 2 * t)

    def _player_position(self) -> tuple[float, float]:
        old, new, t = self._previous.position, self._observation.position, self._progress()
        row, col = old.row + (new.row - old.row) * t, old.col + (new.col - old.col) * t
        if self._bump:  # petit élan contre l'obstacle, puis retour
            push = 0.18 * sin(pi * t)
            row, col = row + self._bump[0] * push, col + self._bump[1] * push
        return row, col

    def _ground_layer(self) -> pygame.Surface:
        """Cases connues, redessinées seulement après un tour ou un redimensionnement."""
        observation, size = self._observation, self.tile_size
        key = (observation.turn, size)
        if self._ground is not None and self._ground_key == key:
            return self._ground
        ground = pygame.Surface((size * observation.cols, size * observation.rows))
        ground.fill(theme.BACKGROUND)
        for r, tiles in enumerate(observation.tiles):
            for c, tile in enumerate(tiles):
                if tile.terrain is not Terrain.UNKNOWN:
                    self._draw_tile(ground, Position(r, c), tile)
        self._ground, self._ground_key = ground, key
        return ground

    def _draw_tile(self, ground: pygame.Surface, position: Position, tile: TileObservation) -> None:
        size, (row, col) = self.tile_size, position
        corner = (col * size, row * size)
        if tile.terrain is Terrain.WALL:
            below = Position(row + 1, col)
            known = self._observation.in_bounds(below) and self._observation.tile_at(below)
            has_front = bool(known) and known.terrain not in (Terrain.WALL, Terrain.UNKNOWN)
            ground.blit(sprites.wall(size, has_front), corner)
            return
        ground.blit(sprites.floor(size, (row * 7 + col * 13) % 5), corner)
        if tile.terrain is Terrain.START:
            ground.blit(sprites.start_mark(size), corner)
        if tile.entity is not None and not isinstance(tile.entity, (Key, EnergyBonus)):
            active = isinstance(tile.entity, HazardZone) and tile.entity.is_active(tile.last_seen_turn)
            ground.blit(sprites.entity(size, tile.entity, active), corner)
            if isinstance(tile.entity, Door) and self._observation.rules.three_doors:
                self._draw_door_letter(ground, position, tile.entity)

    def _draw_door_letter(self, ground: pygame.Surface, position: Position, door: Door) -> None:
        center, size = self._to_board(position.row, position.col), self.tile_size
        pygame.draw.circle(ground, theme.BACKGROUND, center, round(size * 0.36))
        color = theme.MUTED if door.sealed else theme.KEY_COLORS[door.key_id]
        pygame.draw.circle(ground, color, center, round(size * 0.36), max(1, size // 14))
        theme.draw_text(
            ground, "×" if door.sealed else DOOR_LETTERS[door.key_id], round(size * 0.5), color, center,
            bold=True, anchor="center",
        )

    def _hide_unknown_tiles(self, board: pygame.Surface) -> None:
        """La lumière ne doit pas déborder sur les cases inconnues."""
        size = self.tile_size
        for r, tiles in enumerate(self._observation.tiles):
            for c, tile in enumerate(tiles):
                if tile.terrain is Terrain.UNKNOWN:
                    board.fill(theme.BACKGROUND, (c * size, r * size, size, size))

    def _draw_animated_tiles(self, board: pygame.Surface) -> None:
        """Portail et objets flottants, figés lorsqu'ils ne sont plus en vue."""
        size = self.tile_size
        for r, tiles in enumerate(self._observation.tiles):
            for c, tile in enumerate(tiles):
                if tile.terrain is not Terrain.EXIT and not isinstance(tile.entity, (Key, EnergyBonus)):
                    continue
                visible = tile.visibility is Visibility.VISIBLE
                time = self._time if visible else 0.0
                x, y = self._to_board(r, c)
                if tile.terrain is Terrain.EXIT:
                    theme.draw_glow(board, (x, y), size * (2.4 + 0.2 * sin(time * 3)), theme.CYAN, 136)
                    sprite = sprites.portal(size, int(time * 18) % 24)
                else:
                    is_key = isinstance(tile.entity, Key)
                    color = theme.KEY_COLORS[tile.entity.key_id] if is_key else theme.GREEN
                    theme.draw_glow(board, (x, y), size * 1.5, color, 88)
                    sprite = sprites.entity(size, tile.entity)
                    y += round(size * 0.05 * sin(time * 3.5 + c))
                board.blit(sprite, sprite.get_rect(center=(x, y)))

    def _draw_enemies(self, board: pygame.Surface) -> None:
        size, t = self.tile_size, self._progress()
        before = {e.enemy.enemy_id: e for e in self._previous.enemies}
        for seen in self._observation.enemies:
            row, col = seen.enemy.position
            if not seen.visible:
                sprite = sprites.ghost_enemy(size)
                board.blit(sprite, sprite.get_rect(center=self._to_board(row, col)))
                continue
            old = before.get(seen.enemy.enemy_id)
            if old is not None and old.visible:
                start = old.enemy.position
                row, col = start.row + (row - start.row) * t, start.col + (col - start.col) * t
            x, y = self._to_board(row, col)
            stunned = seen.enemy.cooldown > 0
            theme.draw_glow(board, (x, y), size * 1.8, theme.MUTED if stunned else theme.RED, 96)
            sprite = sprites.enemy(size, stunned)
            y += round(size * 0.05 * sin(self._time * 4))
            board.blit(sprite, sprite.get_rect(center=(x, y)))

    def _draw_fog(self, board: pygame.Surface) -> None:
        """Un pixel par case, agrandi avec lissage : les bords du brouillard sont doux."""
        observation = self._observation
        mask = pygame.Surface((observation.cols, observation.rows), pygame.SRCALPHA)
        for r, row in enumerate(self._fog):
            for c, level in enumerate(row):
                mask.set_at((c, r), (*theme.BACKGROUND, round(255 * level)))
        board.blit(pygame.transform.smoothscale(mask, board.get_size()), (0, 0))

    def _draw_effects(self, board: pygame.Surface, player_center: tuple[int, int]) -> None:
        size = self.tile_size
        if self._ring_age is not None:
            t = self._ring_age / 0.6
            radius = round(size * (0.4 + (self._observation.rules.inspect_radius + 0.6) * t))
            layer = pygame.Surface((2 * radius + 4, 2 * radius + 4), pygame.SRCALPHA)
            color = (*theme.CYAN, round(220 * max(0.0, 1 - t)))
            pygame.draw.circle(layer, color, layer.get_rect().center, radius, max(2, size // 10))
            board.blit(layer, layer.get_rect(center=player_center))
        for particle in self._particles:
            fade = 1 - particle.age / particle.life
            center = (round(particle.col * size), round(particle.row * size))
            color = theme.mix(theme.BACKGROUND, particle.color, fade)
            pygame.draw.circle(board, color, center, max(1, round(size * 0.07 * fade)))
        for text in self._texts:
            x, y = self._to_board(text.position.row - 0.7 - 0.8 * text.age, text.position.col)
            alpha = round(255 * (1 - text.age))
            theme.draw_text(
                board, text.text, round(size * 0.7) + 6, text.color, (x, y),
                bold=True, anchor="center", alpha=alpha,
            )
