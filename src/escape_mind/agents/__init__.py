"""Agents capables de jouer. Pour ajouter MCTS, il suffit de l'inscrire dans ``AGENTS``."""

from collections.abc import Callable

from escape_mind.agents.base_agent import BaseAgent
from escape_mind.agents.random_agent import RandomAgent

#: Nom -> fabrique ``seed -> agent``. L'entrée « mcts » activera le Mode IA du menu.
AGENTS: dict[str, Callable[[int | None], BaseAgent]] = {
    "random": RandomAgent,
}

__all__ = ["AGENTS", "BaseAgent", "RandomAgent"]
