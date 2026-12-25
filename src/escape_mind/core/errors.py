"""Erreurs explicites levées par le moteur."""


class EscapeMindError(Exception):
    """Classe mère de toutes les erreurs du projet."""


class InvalidActionError(EscapeMindError):
    """L'action fournie n'est pas un membre de ``Action``. L'état n'a pas changé."""


class GameOverError(EscapeMindError):
    """Une action a été demandée alors que la partie est terminée."""


class NotResetError(EscapeMindError):
    """L'environnement est utilisé avant le premier ``reset()``."""


class MazeGenerationError(EscapeMindError):
    """Aucun labyrinthe valide n'a été produit dans le nombre d'essais autorisé."""
