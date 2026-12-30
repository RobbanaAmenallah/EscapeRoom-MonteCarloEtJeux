from escape_mind import Difficulty
from escape_mind.progression import AdaptiveDifficulty

EASY, MEDIUM, HARD = Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD


def levels(results, start=EASY):
    progression = AdaptiveDifficulty(start)
    path = []
    for victory in results:
        progression.record(victory)
        path.append(progression.level)
    return path


def test_two_wins_in_a_row_raise_the_level():
    assert levels([True, True, True, True]) == [EASY, MEDIUM, MEDIUM, HARD]


def test_two_defeats_in_a_row_lower_the_level():
    assert levels([False, False, False, False], HARD) == [HARD, MEDIUM, MEDIUM, EASY]


def test_mixed_results_keep_the_level():
    assert set(levels([True, False] * 5, MEDIUM)) == {MEDIUM}


def test_level_stays_within_bounds_and_change_is_reported():
    assert set(levels([False] * 6)) == {EASY} and set(levels([True] * 6, HARD)) == {HARD}
    progression = AdaptiveDifficulty()
    assert [progression.record(True) for _ in range(2)] == [0, 1]
    assert [progression.record(False) for _ in range(2)] == [0, -1]
    assert progression.level is EASY
