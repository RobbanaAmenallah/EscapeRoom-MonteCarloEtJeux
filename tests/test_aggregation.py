"""Combinaison des résultats de plusieurs mondes."""

import pytest
from conftest import DOWN, LEFT, RIGHT, UP

from escape_mind.ai.aggregation import aggregate, select_action
from escape_mind.ai.mcts import RootActionResult, SearchResult


def world(**values):
    """Un monde où chaque action a reçu 10 visites de valeur moyenne donnée."""
    names = {"up": UP, "down": DOWN, "left": LEFT, "right": RIGHT}
    return SearchResult({
        names[name]: RootActionResult(10, 10 * value, victories=5, defeats=3)
        for name, value in values.items()
    }, iterations=10 * len(values))


#: L'exemple illustratif du cahier des charges.
EXAMPLE = [
    world(up=10, down=30, left=-10, right=40),
    world(up=-20, down=40, left=10, right=-30),
    world(up=30, down=20, left=0, right=20),
]


def by_action(results, weights=None):
    return {item.action: item for item in aggregate(results, weights)}


def test_uniform_mean_of_the_worlds():
    summary = by_action(EXAMPLE)
    assert summary[UP].mean_value == pytest.approx(20 / 3)
    assert summary[DOWN].mean_value == pytest.approx(30)
    assert summary[LEFT].mean_value == pytest.approx(0)
    assert summary[RIGHT].mean_value == pytest.approx(10)
    assert select_action(aggregate(EXAMPLE)) is DOWN
    assert summary[DOWN].visits == 30 and summary[DOWN].success_rate == 0.5


def test_weights_are_normalized():
    assert by_action(EXAMPLE, [2, 0, 0])[RIGHT].mean_value == pytest.approx(40)
    small, large = by_action(EXAMPLE, [1, 2, 1]), by_action(EXAMPLE, [10, 20, 10])
    assert small[UP].mean_value == pytest.approx(large[UP].mean_value) == pytest.approx(0)
    with pytest.raises(ValueError):
        aggregate(EXAMPLE, [1, 1])


def test_majority_vote():
    # Droite gagne dans deux mondes sur trois, malgré une moyenne plus faible.
    results = [world(left=1.0, right=1.1), world(left=1.0, right=1.1), world(left=1.0, right=-9)]
    summary = aggregate(results)
    assert select_action(summary, "majority_vote") is RIGHT
    assert select_action(summary, "mean_value") is LEFT


def test_shared_votes_on_ties():
    summary = by_action([world(left=1.0, right=1.0)])
    assert summary[LEFT].votes == summary[RIGHT].votes == 0.5


def test_cautious_method_penalizes_variability():
    results = [world(left=0.5, right=1.6), world(left=0.5, right=-0.4)]
    summary = aggregate(results)
    assert select_action(summary, "mean_value") is RIGHT
    assert select_action(summary, "cautious", caution=0.5) is LEFT


def test_missing_value_is_not_replaced_by_zero():
    results = [world(left=-1.0, right=-0.5), world(left=-1.0)]
    summary = by_action(results)
    assert summary[RIGHT].mean_value == -0.5 and summary[RIGHT].worlds == 1
    # Droite n'a été vue que dans un monde sur deux : la comparaison serait injuste.
    assert select_action(aggregate(results)) is LEFT


def test_ties_are_deterministic_and_empty_results_give_no_action():
    assert select_action(aggregate([world(right=1.0, left=1.0)])) is LEFT  # ordre fixe
    assert select_action(aggregate([])) is None
    assert select_action(aggregate([SearchResult()])) is None
    with pytest.raises(ValueError):
        select_action(aggregate(EXAMPLE), "unknown")
