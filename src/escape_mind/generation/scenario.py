"""Petits mondes dessinés en texte : tests, démonstrations et mise au point de l'IA."""

from collections.abc import Callable

from escape_mind.config import CONFIGS, KEY_IDS, GameConfig
from escape_mind.core.enums import Difficulty, Terrain, TrapKind
from escape_mind.core.game_state import GameState
from escape_mind.core.maze import Maze
from escape_mind.core.position import Position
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

LEGEND = """
#  mur                    .  sol
S  départ                 E  sortie
a, b, c, d  clés          A, B, C, D  portes correspondantes
^  piège énergétique      ?  piège probabiliste
!  piège à usage unique   O  obstacle caché
~  zone dangereuse        +  bonus d'énergie
M  ennemi
"""

_ENTITY_BUILDERS: dict[str, Callable[[GameConfig], Entity]] = {
    "^": lambda c: Trap(TrapKind.ENERGY, c.energy_trap_damage),
    "?": lambda c: Trap(
        TrapKind.PROBABILISTIC, c.probabilistic_trap_damage, c.probabilistic_trap_chance
    ),
    "!": lambda c: Trap(TrapKind.SINGLE_USE, c.single_use_trap_damage, single_use=True),
    "O": lambda c: HiddenObstacle(),
    "~": lambda c: HazardZone(c.hazard_damage, c.hazard_period, c.hazard_active_turns),
    "+": lambda c: EnergyBonus(c.bonus_energy),
}
_TERRAIN = {"#": Terrain.WALL, "S": Terrain.START, "E": Terrain.EXIT}

#: Labyrinthe de référence : clé, porte, piège, obstacle caché et bonus.
REFERENCE_SCENARIO = """
#########
#S..#..+#
#.#.#.#.#
#a#.A.#^#
###.#.#.#
#...#.O.#
#.###.#.#
#.....#E#
#########
"""


def parse_scenario(text: str, config: GameConfig = CONFIGS[Difficulty.EASY]) -> GameState:
    """Transforme un dessin (voir ``LEGEND``) en état initial.

    Les dimensions et quantités de ``config`` décrivent le générateur : elles ne
    s'appliquent pas à un scénario. Seules les règles de jeu sont utilisées.
    """
    lines = text.split()
    terrain = []
    entities: dict[Position, Entity] = {}
    enemies: list[Enemy] = []
    for r, line in enumerate(lines):
        terrain.append(tuple(_TERRAIN.get(symbol, Terrain.FLOOR) for symbol in line))
        for c, symbol in enumerate(line):
            position = Position(r, c)
            if symbol in _ENTITY_BUILDERS:
                entities[position] = _ENTITY_BUILDERS[symbol](config)
            elif symbol in "abcd":
                entities[position] = Key(KEY_IDS["abcd".index(symbol)])
            elif symbol in "ABCD":
                entities[position] = Door(KEY_IDS["ABCD".index(symbol)])
            elif symbol == "M":
                enemies.append(Enemy(len(enemies), position))
            elif symbol not in "#.SE":
                raise ValueError(f"Symbole inconnu en {position} : {symbol!r}")
    return GameState.initial(Maze(tuple(terrain)), config, entities, tuple(enemies))
