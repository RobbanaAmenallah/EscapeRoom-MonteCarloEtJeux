"""Tous les réglages de l'IA, regroupés au même endroit."""

from dataclasses import dataclass, field, replace

from escape_mind.core.enums import GameStatus
from escape_mind.core.reward import (
    DEFEAT_REWARD,
    ENERGY_WEIGHT,
    VICTORY_REWARD,
    RewardContext,
)

AGGREGATIONS = ("mean_value", "majority_vote", "cautious")
ROLLOUT_POLICIES = ("random", "heuristic", "informed")
#: ``tree`` : un arbre par monde (PIMC). ``flat`` : aucun arbre. ``information_set`` : arbre commun.
SEARCHES = ("tree", "flat", "information_set")


@dataclass(frozen=True, slots=True)
class RewardConfig:
    """Récompense utilisée dans les simulations.

    Par défaut, elle est identique à ``default_reward`` du moteur. Le coût d'une action est
    déjà contenu dans la variation d'énergie : ajouter une pénalité par tour le compterait
    deux fois.
    """

    victory: float = VICTORY_REWARD
    defeat: float = DEFEAT_REWARD
    energy_weight: float = ENERGY_WEIGHT

    def __call__(self, context: RewardContext) -> float:
        gained = context.energy_after - context.energy_before
        reward = self.energy_weight * gained / context.max_energy
        if context.status is GameStatus.VICTORY:
            reward += self.victory
        elif context.status is GameStatus.DEFEAT:
            reward += self.defeat
        return reward

    def normalize(self, value: float) -> float:
        """Ramène un retour dans [0, 1], l'échelle supposée par la constante d'UCT."""
        low = self.defeat - self.energy_weight
        high = self.victory + self.energy_weight
        return (value - low) / (high - low)


@dataclass(frozen=True, slots=True)
class MCTSConfig:
    """Paramètres de l'agent. ``time_budget_ms=None`` : budget fixe, donc reproductible."""

    num_determinizations: int = 30
    iterations_per_world: int = 6
    exploration_constant: float = 0.5
    #: Assez grand pour que presque toutes les simulations aillent jusqu'à la fin de la partie.
    rollout_depth: int = 300
    #: 1 : l'énergie borne déjà la partie, et actualiser rendrait l'attente rentable.
    discount_factor: float = 1.0
    time_budget_ms: int | None = None
    aggregation: str = "mean_value"
    rollout_policy: str = "heuristic"
    search: str = "tree"
    seed: int | None = None

    #: Probabilité de jouer au hasard pendant un rollout guidé, pour varier les trajectoires.
    rollout_epsilon: float = 0.0
    #: Hasard ajouté au choix d'un objectif d'exploration pendant un rollout, en cases.
    rollout_noise: float = 0.0
    #: Poids de l'écart-type entre mondes dans l'agrégation « cautious ».
    caution: float = 0.5
    #: S'écarter de l'action heuristique seulement si le gain estimé dépasse ce nombre
    #: d'erreurs-types. ``None`` : toujours jouer la meilleure moyenne (PIMC pur).
    switch_threshold: float | None = 2.0
    #: Conserver d'un tour à l'autre les mondes que la nouvelle observation ne réfute pas.
    keep_worlds: bool = True
    #: Tentatives de génération autorisées par monde demandé.
    attempts_per_world: int = 40
    #: Limite de mémoire : au-delà, l'arbre d'un monde ne grandit plus.
    max_nodes_per_world: int = 20_000
    #: Nombre d'états successeurs conservés pour une même issue publique (voir ``mcts.py``).
    max_similar_outcomes: int = 8
    reward: RewardConfig = field(default_factory=RewardConfig)

    def __post_init__(self) -> None:
        if min(self.num_determinizations, self.iterations_per_world, self.rollout_depth) < 1:
            raise ValueError("Les nombres de mondes, d'itérations et la profondeur doivent être >= 1.")
        if self.exploration_constant < 0:
            raise ValueError("exploration_constant doit être positive ou nulle.")
        if not 0.0 < self.discount_factor <= 1.0:
            raise ValueError("discount_factor doit être dans ]0, 1].")
        if not 0.0 <= self.rollout_epsilon <= 1.0:
            raise ValueError("rollout_epsilon doit être dans [0, 1].")
        if self.time_budget_ms is not None and self.time_budget_ms < 1:
            raise ValueError("time_budget_ms doit être strictement positif.")
        if min(self.attempts_per_world, self.max_nodes_per_world, self.max_similar_outcomes) < 1:
            raise ValueError("Les limites de génération et de mémoire doivent être >= 1.")
        if self.aggregation not in AGGREGATIONS:
            raise ValueError(f"aggregation doit être l'une de {AGGREGATIONS}.")
        if self.rollout_policy not in ROLLOUT_POLICIES:
            raise ValueError(f"rollout_policy doit être l'une de {ROLLOUT_POLICIES}.")
        if self.search not in SEARCHES:
            raise ValueError(f"search doit être l'une de {SEARCHES}.")

    def with_changes(self, **changes) -> "MCTSConfig":
        return replace(self, **changes)


#: Ajustés d'après le temps de calcul mesuré. Le test d'écart compare les mondes entre eux : il en faut
#: plusieurs. Au-delà de 5, aucun effet significatif n'a été mesuré (docs/EXPERIMENTAL_RESULTS.md).
PROFILES: dict[str, MCTSConfig] = {
    "rapide": MCTSConfig(num_determinizations=10, iterations_per_world=6),
    "standard": MCTSConfig(num_determinizations=30, iterations_per_world=6),
    "avance": MCTSConfig(num_determinizations=60, iterations_per_world=12),
}
