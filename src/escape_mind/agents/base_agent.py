"""Contrat commun à tous les agents."""

from abc import ABC, abstractmethod

from escape_mind.agents.decision_report import DecisionReport
from escape_mind.core.actions import Action
from escape_mind.core.observation import Observation


class BaseAgent(ABC):
    """Un agent choisit une action à partir de la seule observation publique."""

    @abstractmethod
    def choose_action(self, observation: Observation) -> Action:
        """Renvoie l'action à jouer. ``observation.available_actions`` liste les candidates."""

    def start_episode(self) -> None:
        """Appelée avant chaque partie, pour oublier la précédente. Facultative."""

    def observe(self, observation: Observation) -> None:
        """Signale un tour joué par quelqu'un d'autre (mode assisté). Facultative."""

    def cancel(self) -> None:
        """Demande d'abréger la réflexion en cours, depuis un autre fil. Facultative."""

    @property
    def last_report(self) -> DecisionReport | None:
        """Explication de la dernière décision, affichée par l'interface. Facultative."""
        return None
