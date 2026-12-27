"""Combine les recherches menées dans plusieurs mondes en une seule décision."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, stdev

from escape_mind.ai.mcts import SearchResult
from escape_mind.core.actions import Action


@dataclass(frozen=True, slots=True)
class AggregatedAction:
    """Bilan d'une action sur l'ensemble des mondes où elle a été essayée."""

    action: Action
    worlds: int
    visits: int
    mean_value: float
    #: Écart-type de la valeur moyenne d'un monde à l'autre.
    deviation: float
    success_rate: float
    defeat_rate: float
    #: Poids des mondes où cette action est la meilleure.
    votes: float


def aggregate(
    results: Sequence[SearchResult], weights: Sequence[float] | None = None
) -> list[AggregatedAction]:
    """Q(a) = somme des w_j * Q_j(a), où les poids (uniformes par défaut) sont normalisés.

    Une valeur manquante n'est jamais remplacée par zéro : la moyenne ne porte que sur les
    mondes où l'action a été essayée, et ``worlds`` indique leur nombre.
    """
    if weights is None:
        weights = [1.0] * len(results)
    if len(weights) != len(results) or any(w < 0 for w in weights):
        raise ValueError("Il faut un poids positif ou nul par monde.")

    votes: dict[Action, float] = {}
    order: list[Action] = []
    for result, weight in zip(results, weights):
        order += [a for a in result.actions if a not in order]
        if result.actions:
            top = max(stats.mean_reward for stats in result.actions.values())
            winners = [a for a, s in result.actions.items() if s.mean_reward == top]
            for action in winners:  # une égalité partage le vote
                votes[action] = votes.get(action, 0.0) + weight / len(winners)

    summary = []
    for action in sorted(order, key=lambda a: list(Action).index(a)):
        found = [(r.actions[action], w) for r, w in zip(results, weights) if action in r.actions]
        total = sum(weight for _, weight in found)
        if total == 0:
            continue
        mean = sum(w * s.mean_reward for s, w in found) / total
        variance = sum(w * (s.mean_reward - mean) ** 2 for s, w in found) / total
        visits = sum(s.visits for s, _ in found)
        summary.append(
            AggregatedAction(
                action, len(found), visits, mean, sqrt(variance),
                sum(s.victories for s, _ in found) / visits,
                sum(s.defeats for s, _ in found) / visits,
                votes.get(action, 0.0),
            )
        )
    return summary


def select_action(
    summary: Sequence[AggregatedAction], method: str = "mean_value", caution: float = 0.5
) -> Action | None:
    """Meilleure action, ou ``None`` si aucune n'a été évaluée.

    Budget insuffisant : seules les actions essayées dans le plus grand nombre de mondes sont
    comparées, car une moyenne sur moins de mondes n'est pas comparable. Égalités : valeur
    moyenne, puis visites, puis ordre fixe des actions.
    """
    if not summary:
        return None
    coverage = max(item.worlds for item in summary)
    candidates = [item for item in summary if item.worlds == coverage]
    scores = {
        "mean_value": lambda item: item.mean_value,
        "majority_vote": lambda item: item.votes,
        "cautious": lambda item: item.mean_value - caution * item.deviation,
    }
    if method not in scores:
        raise ValueError(f"Méthode d'agrégation inconnue : {method}")
    score = scores[method]
    return max(candidates, key=lambda item: (score(item), item.mean_value, item.visits)).action


def is_significantly_better(
    results: Sequence[SearchResult], action: Action, reference: Action, threshold: float
) -> bool:
    """L'avantage de ``action`` sur ``reference`` dépasse-t-il le bruit entre les mondes ?

    Comparaison appariée : dans chaque monde j, d_j = Q_j(action) - Q_j(reference). L'avantage
    est retenu si la moyenne des d_j dépasse ``threshold`` erreurs-types. Deux déplacements
    voisins ont des valeurs presque égales ; sans ce test, l'agent change d'avis à chaque tour.
    """
    differences = [
        result.actions[action].mean_reward - result.actions[reference].mean_reward
        for result in results
        if action in result.actions and reference in result.actions
    ]
    if len(differences) < 2:
        return bool(differences) and differences[0] > 0
    error = stdev(differences) / sqrt(len(differences))
    return fmean(differences) > threshold * error
