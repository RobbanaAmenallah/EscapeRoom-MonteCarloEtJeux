"""Lancement d'ESCAPE MIND.

    python main.py                                       jeu avec interface graphique
    python main.py --difficulty hard --seed 42           partie directe et reproductible
    python main.py --agent random                        regarder l'agent de test
    python main.py --headless --episodes 100 --export results/random.csv
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from escape_mind.agents import AGENTS  # noqa: E402
from escape_mind.config import CONFIGS  # noqa: E402
from escape_mind.core.enums import Difficulty  # noqa: E402


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    levels = [difficulty.value for difficulty in Difficulty]
    parser.add_argument("--difficulty", choices=levels, default=levels[0])
    parser.add_argument("--seed", type=int, help="graine du labyrinthe (sinon aléatoire)")
    parser.add_argument("--agent", choices=sorted(AGENTS), help="fait jouer un agent")
    parser.add_argument("--no-dynamics", action="store_true", help="sans ennemis ni zones")
    parser.add_argument("--headless", action="store_true", help="parties sans interface")
    parser.add_argument("--episodes", type=int, default=10, help="nombre de parties sans interface")
    parser.add_argument("--export", type=Path, help="fichier de résultats .csv ou .json")
    arguments = parser.parse_args()
    if arguments.export and not arguments.headless:
        parser.error("--export s'utilise avec --headless.")
    if arguments.export and arguments.export.suffix not in (".csv", ".json"):
        parser.error("--export attend un fichier .csv ou .json.")
    if arguments.episodes < 1:
        parser.error("--episodes doit être strictement positif.")
    return arguments


def run_headless(arguments: argparse.Namespace) -> None:
    from escape_mind.core.environment import Environment
    from escape_mind.experiments import export_stats, run_episode

    config = CONFIGS[Difficulty(arguments.difficulty)]
    if arguments.no_dynamics:
        config = config.without_dynamics()
    first_seed = arguments.seed or 0
    agent_name = arguments.agent or "random"
    agent = AGENTS[agent_name](first_seed)
    environment = Environment(config)
    seeds = range(first_seed, first_seed + arguments.episodes)
    stats = [run_episode(environment, agent, seed) for seed in seeds]

    victories = sum(episode.victory for episode in stats)
    print(f"Agent « {agent_name} », niveau {config.name}, {len(stats)} parties")
    print(f"Victoires : {victories} ({victories / len(stats):.0%})")
    print(f"Tours en moyenne : {sum(episode.turns for episode in stats) / len(stats):.1f}")
    if arguments.export:
        print(f"Résultats enregistrés dans {export_stats(stats, arguments.export)}")


def run_graphical(arguments: argparse.Namespace) -> None:
    try:
        from escape_mind.ui.app import App
    except ModuleNotFoundError as error:
        if error.name != "pygame":
            raise
        sys.exit("Pygame est absent : lancez « pip install -r requirements.txt ».")
    app = App(Difficulty(arguments.difficulty), dynamics=not arguments.no_dynamics)
    if arguments.seed is not None or arguments.agent:
        app.start_game(arguments.agent, arguments.seed)
    app.run()


if __name__ == "__main__":
    options = parse_arguments()
    if options.headless:
        run_headless(options)
    else:
        run_graphical(options)
