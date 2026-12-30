"""Agents capables de jouer. Pour en ajouter un, il suffit de l'inscrire dans ``AGENTS``."""

from collections.abc import Callable
from functools import partial
from random import Random

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.agents.heuristic_agent import HeuristicAgent
from escape_mind.agents.mcts_agent import MCTSAgent
from escape_mind.agents.random_agent import RandomAgent
from escape_mind.ai.config import PROFILES


#: Agents à simulations : même agent, seule la recherche change.
SEARCH_AGENTS: dict[str, str] = {"mcts": "tree", "flat": "flat", "ismcts": "information_set"}


def make_mcts_agent(
    seed: int | None = None, profile: str = "standard", time_budget_ms: int | None = None,
    name: str = "mcts",
) -> MCTSAgent:
    """``name`` : une clé de ``SEARCH_AGENTS``."""
    return MCTSAgent(PROFILES[profile].with_changes(
        seed=seed, time_budget_ms=time_budget_ms, search=SEARCH_AGENTS[name]
    ))


#: Nom -> fabrique ``seed -> agent``.
AGENTS: dict[str, Callable[[int | None], BaseAgent]] = {
    "random": RandomAgent,
    "heuristic": HeuristicAgent,
    **{name: partial(make_mcts_agent, name=name) for name in SEARCH_AGENTS},
}


def agent_seed(maze_seed: int | None) -> int | None:
    """Graine d'agent dérivée de celle du labyrinthe, sans permettre de la retrouver."""
    return None if maze_seed is None else Random(f"escape-mind:agent-seed:{maze_seed}").getrandbits(64)


__all__ = [
    "AGENTS", "SEARCH_AGENTS", "BaseAgent", "HeuristicAgent", "MCTSAgent", "RandomAgent", "agent_seed",
    "make_mcts_agent",
]
