"""Outils communs : fabriquer un petit monde à partir d'un dessin."""

from dataclasses import replace

import pytest

from escape_mind import CONFIGS, Action, Difficulty, Environment
from escape_mind.core.enums import LEVELS
from escape_mind.generation.scenario import parse_scenario

UP, DOWN = Action.MOVE_UP, Action.MOVE_DOWN
LEFT, RIGHT = Action.MOVE_LEFT, Action.MOVE_RIGHT
INSPECT, WAIT = Action.INSPECT, Action.WAIT


def make_state(text, **rules):
    return parse_scenario(text, replace(CONFIGS[Difficulty.EASY], **rules))


def make_env(text, seed=0, **rules):
    environment = Environment.from_scenario(make_state(text, **rules))
    environment.reset(seed)
    return environment


def play(environment, *actions):
    """Enchaîne des actions et renvoie le dernier résultat."""
    result = None
    for action in actions:
        result = environment.step(action)
    return result


def event_types(result):
    events = result.info.events if hasattr(result, "info") else result.events
    return [event.type for event in events]


@pytest.fixture(params=list(Difficulty), ids=lambda d: d.value)
def difficulty(request):
    return request.param


@pytest.fixture(params=LEVELS, ids=lambda d: d.value)
def classic_difficulty(request):
    """Niveaux au plan inconnu, où chaque porte a sa clé (sans le mode « Trois portes »)."""
    return request.param
