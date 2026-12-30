"""Quelle porte chaque agent choisit-il, et avec quel succès ?

    python benchmarks/three_doors_choices.py --games 100 --workers 4

Les agents affrontent les mêmes labyrinthes. S'y ajoutent trois joueurs qui prennent toujours la
même porte : ils montrent qu'aucune n'est la bonne à chaque fois.
"""

import argparse
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from escape_mind.agents import AGENTS, agent_seed  # noqa: E402
from escape_mind.agents.base_agent import BaseAgent  # noqa: E402
from escape_mind.ai.explorer import step_along  # noqa: E402
from escape_mind.core.enums import Difficulty, GameStatus, Terrain  # noqa: E402
from escape_mind.core.environment import Environment  # noqa: E402
from escape_mind.core.events import EventType  # noqa: E402
from escape_mind.core.position import Position, neighbours  # noqa: E402
from escape_mind.entities import Door, Key  # noqa: E402
from escape_mind.generation.three_doors import DETOUR, DOOR_LETTERS, LOCKED, SHORTCUT  # noqa: E402


class FixedDoorAgent(BaseAgent):
    """Prend toujours la même porte, après être allé chercher la clé si nécessaire."""

    def __init__(self, color: str) -> None:
        self._color = color

    def choose_action(self, observation):
        cells = {
            Position(r, c): tile for r, row in enumerate(observation.tiles) for c, tile in enumerate(row)
        }
        others = {
            p for p, t in cells.items()
            if isinstance(t.entity, Door) and t.entity.key_id != self._color
        }
        key = next((p for p, t in cells.items() if isinstance(t.entity, Key)), None)
        goal = key if self._color == LOCKED and key else observation.find_terrain(Terrain.EXIT)[0]
        came_from, queue = {observation.position: None}, [observation.position]
        for cell in queue:
            for other in neighbours(cell):
                if cells[other].terrain is Terrain.WALL or other in others or other in came_from:
                    continue
                came_from[other] = cell
                queue.append(other)
        path, cell = [], goal
        while came_from[cell] is not None:
            path.append(cell)
            cell = came_from[cell]
        return step_along(observation.position, path, {}, observation.turn)


PLAYERS = {
    "Toujours A (raccourci)": SHORTCUT, "Toujours B (détour)": DETOUR, "Toujours C (clé)": LOCKED,
    "heuristic": None, "mcts": None, "flat": None, "ismcts": None,
}


def play(job: tuple[str, int]) -> tuple[str, int, str, bool, int]:
    name, seed = job
    color = PLAYERS[name]
    agent = FixedDoorAgent(color) if color else AGENTS[name](agent_seed(seed))
    environment = Environment(Difficulty.THREE_DOORS)
    observation = environment.reset(seed)
    agent.start_episode()
    choice = "aucune"
    while not observation.is_terminal:
        observation = environment.step(agent.choose_action(observation)).observation
        if any(event.type is EventType.DOOR_SEALED for event in observation.events):
            doors = [t.entity for row in observation.tiles for t in row if isinstance(t.entity, Door)]
            choice = DOOR_LETTERS[next(door.key_id for door in doors if door.is_open)]
    return name, seed, choice, observation.status is GameStatus.VICTORY, observation.energy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--players", nargs="+", choices=list(PLAYERS), default=list(PLAYERS))
    arguments = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    jobs = [(name, seed) for name in arguments.players for seed in range(arguments.games)]
    with ProcessPoolExecutor(arguments.workers) as pool:
        results = list(pool.map(play, jobs))
    print("| Joueur | Victoires | Énergie (victoires) | Porte A | Porte B | Porte C | Aucune |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name in arguments.players:
        mine = [r for r in results if r[0] == name]
        won = [r[4] for r in mine if r[3]]
        doors = Counter(r[2] for r in mine)
        energy = f"{sum(won) / len(won):.0f}" if won else "–"
        columns = " | ".join(str(doors[d]) for d in ("A", "B", "C", "aucune"))
        print(f"| {name} | {len(won)}/{len(mine)} | {energy} | {columns} |")


if __name__ == "__main__":
    main()
