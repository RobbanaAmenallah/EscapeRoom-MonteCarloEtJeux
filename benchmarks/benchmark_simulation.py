"""Mesure la vitesse du moteur de simulation, sans interface graphique.

Usage : python benchmarks/benchmark_simulation.py [--transitions 50000]
"""

import argparse
import platform
import sys
import time
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from escape_mind import (  # noqa: E402
    CONFIGS,
    Difficulty,
    Environment,
    advance_in_place,
    available_actions,
    simulate_transition,
)
from escape_mind.generation.maze_generator import generate_state  # noqa: E402


def measure(initial, transitions: int, copy_each_step: bool) -> tuple[float, int]:
    """Actions aléatoires ; une partie terminée repart d'une copie de l'état initial."""
    rng, state, finished = Random(0), initial.copy(), 0
    begin = time.perf_counter()
    for _ in range(transitions):
        if state.is_terminal:
            state = initial.copy()
            finished += 1
        action = rng.choice(available_actions(state))
        if copy_each_step:
            state = simulate_transition(state, action, rng).state
        else:
            advance_in_place(state, action, rng)
    return time.perf_counter() - begin, finished


def measure_real_steps(difficulty: Difficulty, steps: int) -> float:
    """Partie réelle : transition, mémoire et observation."""
    environment, rng = Environment(difficulty), Random(0)
    observation = environment.reset(0)
    elapsed = 0.0
    for _ in range(steps):
        if observation.is_terminal:
            observation = environment.reset(0)
        action = rng.choice(observation.available_actions)
        begin = time.perf_counter()
        observation = environment.step(action).observation
        elapsed += time.perf_counter() - begin
    return elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transitions", type=int, default=50_000)
    transitions = parser.parse_args().transitions
    if transitions < 10_000:
        parser.error("Au moins 10 000 transitions sont nécessaires pour une mesure fiable.")

    print(f"Python {platform.python_version()} - {platform.system()} {platform.machine()}")
    print(f"{transitions} transitions par mesure, choix aléatoire de l'action compris\n")
    print(f"{'Niveau':<10}{'simulate_transition':>24}{'advance_in_place':>22}{'Environment.step':>22}")
    for difficulty, config in CONFIGS.items():
        initial = generate_state(config, 0)
        copying, finished = measure(initial, transitions, True)
        in_place, _ = measure(initial, transitions, False)
        real = measure_real_steps(difficulty, 1000)
        print(
            f"{config.name:<10}{transitions / copying:>20,.0f}/s"
            f"{transitions / in_place:>20,.0f}/s{1000 / real:>20,.0f}/s"
            f"   ({finished} parties terminées)"
        )


if __name__ == "__main__":
    main()
