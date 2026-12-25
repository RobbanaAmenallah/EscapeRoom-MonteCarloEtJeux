"""État complet d'un monde, réel ou hypothétique."""

from dataclasses import dataclass, field

from escape_mind.config import GameConfig
from escape_mind.core.enums import GameStatus
from escape_mind.core.maze import Maze
from escape_mind.core.player import Player
from escape_mind.core.position import Position
from escape_mind.entities import Enemy, Entity


@dataclass(slots=True)
class GameState:
    """Monde complet, informations cachées comprises.

    L'état de la partie réelle reste privé à ``Environment``. L'IA ne manipule que
    des ``GameState`` hypothétiques qu'elle a construits depuis une observation.
    """

    maze: Maze
    config: GameConfig
    player: Player
    entities: dict[Position, Entity] = field(default_factory=dict)
    enemies: tuple[Enemy, ...] = ()

    @classmethod
    def initial(
        cls,
        maze: Maze,
        config: GameConfig,
        entities: dict[Position, Entity] | None = None,
        enemies: tuple[Enemy, ...] = (),
    ) -> "GameState":
        """État de début de partie : personnage au départ, énergie initiale."""
        player = Player(maze.start, config.initial_energy, config.max_energy)
        return cls(maze, config, player, dict(entities or {}), tuple(enemies))

    def copy(self) -> "GameState":
        """Copie indépendante et rapide.

        Seuls le personnage et le dictionnaire sont dupliqués : le labyrinthe, la
        configuration, les entités et les ennemis sont immuables, donc partageables.
        """
        return GameState(
            self.maze, self.config, self.player.copy(), self.entities.copy(), self.enemies
        )

    @property
    def turn(self) -> int:
        return self.player.turns

    @property
    def status(self) -> GameStatus:
        return self.player.status

    @property
    def is_terminal(self) -> bool:
        return self.player.status is not GameStatus.RUNNING
