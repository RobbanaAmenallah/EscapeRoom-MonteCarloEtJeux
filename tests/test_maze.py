import pytest

from escape_mind import Maze, Position, Terrain
from escape_mind.core.visibility import cells_in_sight, has_line_of_sight

from conftest import make_state


def test_start_exit_and_dimensions_are_deduced_from_terrain():
    maze = make_state("##### #S.E# #####").maze
    assert (maze.rows, maze.cols) == (3, 5)
    assert maze.start == Position(1, 1)
    assert maze.exit == Position(1, 3)
    assert maze.walkable == {(1, 1), (1, 2), (1, 3)}


def test_out_of_bounds_access_is_rejected():
    maze = make_state("##### #S.E# #####").maze
    assert not maze.in_bounds(Position(-1, 0))
    with pytest.raises(IndexError):
        maze.terrain_at(Position(-1, 0))


@pytest.mark.parametrize(
    "terrain",
    [
        ((Terrain.START, Terrain.UNKNOWN, Terrain.EXIT),),
        ((Terrain.START, Terrain.FLOOR),),
        ((Terrain.START, Terrain.EXIT), (Terrain.WALL,)),
    ],
    ids=["terrain inconnu", "sortie absente", "grille non rectangulaire"],
)
def test_invalid_grids_are_rejected(terrain):
    with pytest.raises(ValueError):
        Maze(terrain)


def test_walls_and_locked_doors_block_sight():
    state = make_state("####### #S.#.E# #######")
    assert not has_line_of_sight(state, Position(1, 1), Position(1, 4))
    state = make_state("####### #S.A.E# #######")
    assert Position(1, 3) in cells_in_sight(state, Position(1, 2), 2)
    assert Position(1, 4) not in cells_in_sight(state, Position(1, 2), 2)


def test_no_sight_through_a_corner_between_two_walls():
    state = make_state("##### #S#.# ##..# #..E# #####")
    assert Position(2, 2) not in cells_in_sight(state, Position(1, 1), 2)


def test_sight_is_symmetric():
    state = make_state("####### #S..#.# #.#...# #...#.# #.#..E# #######")
    cells = sorted(state.maze.walkable)
    for a in cells:
        for b in cells:
            assert has_line_of_sight(state, a, b) == has_line_of_sight(state, b, a)
