"""Lancement d'ESCAPE MIND.

    python main.py                                       jeu avec interface graphique
    python main.py --difficulty hard --seed 42           partie directe et reproductible
    python main.py --agent mcts --profile standard       regarder l'IA jouer
    python main.py --assisted                            jouer avec les conseils de l'IA
    python main.py --difficulty three_doors --agent mcts le mode « Trois portes »
    python main.py --adaptive                            niveau qui suit vos réussites
    python main.py --duel                                humain contre IA, même labyrinthe
    python main.py --headless --agent mcts --episodes 10 --export results/mcts.csv
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from escape_mind.agents import AGENTS, SEARCH_AGENTS, agent_seed, make_mcts_agent  # noqa: E402
from escape_mind.ai.config import PROFILES  # noqa: E402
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
    parser.add_argument("--assisted", action="store_true", help="jouer avec les conseils de l'IA")
    parser.add_argument("--duel", action="store_true", help="humain puis IA, même labyrinthe")
    parser.add_argument(
        "--profile", choices=list(PROFILES), default=next(iter(PROFILES)), help="budget de l'IA"
    )
    parser.add_argument("--adaptive", action="store_true", help="niveau selon vos réussites")
    parser.add_argument("--no-dynamics", action="store_true", help="sans ennemis ni zones")
    parser.add_argument("--headless", action="store_true", help="parties sans interface")
    parser.add_argument("--episodes", type=int, default=10, help="nombre de parties sans interface")
    parser.add_argument("--export", type=Path, help="fichier de résultats .csv ou .json")
    arguments = parser.parse_args()
    if sum((arguments.assisted, arguments.duel, bool(arguments.agent), arguments.headless)) > 1 and (
        arguments.assisted or arguments.duel
    ):
        parser.error("--assisted et --duel ne se combinent pas avec un autre mode.")
    if arguments.adaptive and (arguments.headless or arguments.agent or arguments.assisted or arguments.duel):
        parser.error("--adaptive ne concerne que les parties jouées par un humain seul.")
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
    if agent_name in SEARCH_AGENTS:
        agent = make_mcts_agent(agent_seed(first_seed), arguments.profile, name=agent_name)
    else:
        agent = AGENTS[agent_name](agent_seed(first_seed))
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
    app.ai_profile = arguments.profile
    app.set_adaptive(arguments.adaptive)
    if arguments.assisted:
        app.start_assisted_game(arguments.seed)
    elif arguments.duel:
        app.start_duel(arguments.seed)
    elif arguments.seed is not None or arguments.agent or arguments.adaptive:
        app.start_game(arguments.agent, arguments.seed)
    app.run()


if __name__ == "__main__":
    options = parse_arguments()
    if options.headless:
        run_headless(options)
    else:
        run_graphical(options)
