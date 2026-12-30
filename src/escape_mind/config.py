"""Toutes les valeurs réglables du jeu, regroupées au même endroit.

``GameConfig`` contient uniquement des règles *publiques* : il est transmis tel
quel dans les observations. La graine d'une partie n'y figure donc jamais.
"""

from dataclasses import dataclass, replace

from escape_mind.core.enums import Difficulty

#: Identifiants de clés disponibles. Une porte et sa clé partagent le même.
KEY_IDS: tuple[str, ...] = ("violet", "cyan", "amber", "emerald")


@dataclass(frozen=True, slots=True)
class GameConfig:
    """Règles d'une partie. Pour modifier une valeur : ``dataclasses.replace``."""

    name: str

    # --- Génération : les quantités sont exactes, pas des maximums ---
    rows: int
    cols: int
    extra_passages: int
    num_doors: int
    num_energy_traps: int
    num_probabilistic_traps: int
    num_single_use_traps: int
    num_hidden_obstacles: int
    num_hazard_zones: int
    num_energy_bonuses: int
    num_enemies: int

    # --- Ressources ---
    initial_energy: int
    max_energy: int
    max_turns: int

    # --- Coût des actions (une tentative bloquée coûte ``move_cost``) ---
    move_cost: int = 1
    inspect_cost: int = 1
    wait_cost: int = 1

    # --- Pièges, zones dangereuses et bonus ---
    energy_trap_damage: int = 8
    probabilistic_trap_damage: int = 12
    probabilistic_trap_chance: float = 0.5
    single_use_trap_damage: int = 15
    bonus_energy: int = 20
    hazard_damage: int = 6
    hazard_period: int = 6
    hazard_active_turns: int = 3

    # --- Ennemis ---
    enemy_damage: int = 10
    enemy_vision: int = 3
    enemy_cooldown: int = 4

    # --- Perception ---
    vision_radius: int = 2
    inspect_radius: int = 1

    # --- Garanties du générateur ---
    max_generation_attempts: int = 200
    #: Le trajet minimal garanti consomme au plus cette part de l'énergie initiale.
    max_path_cost_ratio: float = 0.7

    # --- Mode « Trois portes » : plan connu et choix définitif ---
    three_doors: bool = False
    #: Probabilité qu'un piège soit posé dans le raccourci plutôt que dans le détour.
    shortcut_risk: float = 0.7

    def __post_init__(self) -> None:
        if min(self.rows, self.cols) < 5 or self.rows % 2 == 0 or self.cols % 2 == 0:
            raise ValueError("Les dimensions doivent être impaires et au moins égales à 5.")
        if not 0 < self.initial_energy <= self.max_energy:
            raise ValueError("Il faut 0 < initial_energy <= max_energy.")
        if self.max_turns < 1:
            raise ValueError("max_turns doit être strictement positif.")
        if self.vision_radius < 1 or self.inspect_radius < 0:
            raise ValueError("vision_radius doit être >= 1 et inspect_radius >= 0.")
        if not 0.0 <= self.probabilistic_trap_chance <= 1.0:
            raise ValueError("probabilistic_trap_chance doit être compris entre 0 et 1.")
        if not 0 <= self.num_doors <= len(KEY_IDS):
            raise ValueError(f"num_doors doit être compris entre 0 et {len(KEY_IDS)}.")
        if not 0 <= self.hazard_active_turns <= self.hazard_period or self.hazard_period < 1:
            raise ValueError("Il faut 0 <= hazard_active_turns <= hazard_period.")

    def without_dynamics(self) -> "GameConfig":
        """Même configuration sans ennemis ni zones dangereuses (premiers essais MCTS)."""
        return replace(self, num_enemies=0, num_hazard_zones=0)


CONFIGS: dict[Difficulty, GameConfig] = {
    Difficulty.EASY: GameConfig(
        name="Facile",
        rows=11, cols=11, extra_passages=3, num_doors=1,
        num_energy_traps=1, num_probabilistic_traps=1, num_single_use_traps=1,
        num_hidden_obstacles=1, num_hazard_zones=1, num_energy_bonuses=2, num_enemies=0,
        initial_energy=100, max_energy=100, max_turns=200,
    ),
    Difficulty.MEDIUM: GameConfig(
        name="Moyen",
        rows=17, cols=17, extra_passages=8, num_doors=2,
        num_energy_traps=2, num_probabilistic_traps=2, num_single_use_traps=2,
        num_hidden_obstacles=3, num_hazard_zones=2, num_energy_bonuses=3, num_enemies=1,
        initial_energy=150, max_energy=150, max_turns=300,
    ),
    Difficulty.HARD: GameConfig(
        name="Difficile",
        rows=23, cols=23, extra_passages=16, num_doors=3,
        num_energy_traps=4, num_probabilistic_traps=4, num_single_use_traps=3,
        num_hidden_obstacles=5, num_hazard_zones=4, num_energy_bonuses=5, num_enemies=2,
        initial_energy=220, max_energy=220, max_turns=450,
    ),
    Difficulty.THREE_DOORS: GameConfig(
        name="Trois portes",
        rows=15, cols=21, extra_passages=0, num_doors=3,
        num_energy_traps=3, num_probabilistic_traps=3, num_single_use_traps=2,
        num_hidden_obstacles=0, num_hazard_zones=0, num_energy_bonuses=0, num_enemies=0,
        initial_energy=70, max_energy=70, max_turns=100,
        max_path_cost_ratio=0.95, three_doors=True,
    ),
}
