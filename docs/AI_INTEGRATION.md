# Intégrer l'intelligence artificielle

Ce guide décrit le contrat entre le moteur et un agent. L'agent MCTS du projet le respecte ;
son fonctionnement est expliqué dans [AI_ALGORITHM.md](AI_ALGORITHM.md) et
[DETERMINIZATION.md](DETERMINIZATION.md). Les exemples ci-dessous restent utiles pour écrire
un autre agent **sans modifier le moteur**.

Les exemples s'enchaînent de haut en bas et sont exécutés par `tests/test_docs.py` : s'ils
cessent de correspondre au code, les tests échouent.

## 1. L'idée en une minute

```text
Environment ──Observation──▶ ton agent
     ▲                          │ 1. invente des mondes complets compatibles (déterminisations)
     │                          │ 2. simule dans ces mondes avec simulate_transition (MCTS)
     └────────Action────────────┘ 3. choisit une action
```

L'agent ne voit jamais le vrai `GameState`. Il construit les siens, et les règles qui s'y
appliquent sont exactement celles de la vraie partie, car le code est le même.

## 2. Initialiser l'environnement et lire une observation

```python
from random import Random

from escape_mind import Action, Difficulty, Environment, Position, Terrain, Visibility

env = Environment(Difficulty.EASY)
observation = env.reset(seed=42)      # sans seed : labyrinthe aléatoire

print(observation.position, observation.energy, observation.keys)
print(observation.available_actions)  # actions tentables
```

Pour les premiers essais, on peut retirer ennemis et zones dangereuses :

```python
from escape_mind import CONFIGS

simple_env = Environment(CONFIGS[Difficulty.EASY].without_dynamics())
simple_env.reset(seed=1)
```

### Contenu d'une `Observation`

| Champ | Signification |
|---|---|
| `position`, `energy`, `max_energy`, `keys` | personnage |
| `turn`, `moves`, `traps_triggered` | compteurs |
| `status`, `defeat_cause`, `is_terminal` | état de la partie |
| `tiles[row][col]` ou `tile_at(position)` | connaissance de chaque case |
| `enemies` | ennemis en vue, ou dernière position observée (`visible=False`) |
| `events` | ce qui vient de se passer |
| `available_actions` | actions tentables (vide si la partie est finie) |
| `rules` | `GameConfig` : coûts, dégâts, **nombre exact** de chaque élément |

Chaque case est un `TileObservation` :

| Champ | Signification |
|---|---|
| `terrain` | `Terrain.UNKNOWN` tant que la case n'a jamais été vue |
| `visibility` | `UNKNOWN`, `VISIBLE` ou `REMEMBERED` |
| `entity` | élément **découvert**, sinon `None` |
| `visited` | le personnage y est passé : il n'y a pas d'obstacle caché |
| `inspected` | la case a été inspectée : elle ne cache plus rien |
| `last_seen_turn` | tour de la dernière observation |

> `entity is None` ne veut pas dire « case sûre ». Si `inspected` est faux, un piège peut
> s'y trouver, même si la case a été traversée : un piège probabiliste a pu ne pas se
> déclencher.

```python
tile = observation.tile_at(observation.position)
assert tile.terrain is Terrain.START and tile.visibility is Visibility.VISIBLE

known_exit = observation.find_terrain(Terrain.EXIT)  # () tant que la sortie n'est pas vue
```

## 3. Représenter et appliquer une action

Une action est un membre de l'énumération `Action`. Toute autre valeur lève
`InvalidActionError` sans modifier la partie.

```python
result = env.step(Action.INSPECT)

result.observation    # nouvelle observation
result.reward         # récompense du tour
result.terminated     # victoire ou énergie épuisée
result.truncated      # arrêt par la limite de tours
result.info.events    # événements publics
result.info.blocked   # le déplacement a-t-il échoué ?
```

`available_actions` exclut les murs, obstacles et portes **connus** comme infranchissables.
Une action exclue reste acceptée par `step` : elle coûte simplement un tour.

## 4. Représenter un état hypothétique complet

Un `GameState` réunit cinq éléments :

| Élément | Type | Origine dans une déterminisation |
|---|---|---|
| `maze` | `Maze` (immuable) | cases connues + hypothèses sur les autres |
| `config` | `GameConfig` | `observation.rules` |
| `player` | `Player` | copié de l'observation |
| `entities` | `dict[Position, Entity]` | éléments découverts + éléments supposés |
| `enemies` | `tuple[Enemy, ...]` | ennemis vus + ennemis supposés |

`build_hypothetical_state` s'occupe de `config` et de `player`. Le reste est ton travail.

L'exemple suivant montre **uniquement l'utilisation de l'API**. Son hypothèse est
volontairement irréaliste (tout l'inconnu devient du sol, aucun danger n'est supposé) : ce
n'est pas une bonne déterminisation.

```python
from escape_mind import Maze, build_hypothetical_state, find_inconsistencies

def naive_world(observation, rng):
    grid = [[tile.terrain for tile in row] for row in observation.tiles]
    unknown = [Position(r, c) for r, row in enumerate(grid)
               for c, terrain in enumerate(row) if terrain is Terrain.UNKNOWN]
    for row, col in unknown:
        grid[row][col] = Terrain.FLOOR
    if not observation.find_terrain(Terrain.EXIT):
        row, col = rng.choice(unknown)
        grid[row][col] = Terrain.EXIT

    entities = {Position(r, c): tile.entity for r, row in enumerate(observation.tiles)
                for c, tile in enumerate(row) if tile.entity is not None}
    enemies = tuple(seen.enemy for seen in observation.enemies)
    maze = Maze(tuple(tuple(row) for row in grid))
    return build_hypothetical_state(observation, maze, entities, enemies)

rng = Random(0)
observation = env.get_observation()
state = naive_world(observation, rng)
assert find_inconsistencies(state, observation) == ()
```

`find_inconsistencies` renvoie la liste des contradictions avec l'observation. Utilise-la
dans tes tests de déterminisation, mais pas à chaque simulation, car elle parcourt toute la
grille. Elle ne vérifie ni les quantités ni l'accessibilité de la sortie.

Pour supposer un piège caché, laisse `revealed=False` :

```python
from escape_mind import TrapKind
from escape_mind.entities import HiddenObstacle, Trap

rules = observation.rules
supposed_trap = Trap(TrapKind.ENERGY, rules.energy_trap_damage)
supposed_dice = Trap(TrapKind.PROBABILISTIC, rules.probabilistic_trap_damage,
                     probability=rules.probabilistic_trap_chance)
supposed_once = Trap(TrapKind.SINGLE_USE, rules.single_use_trap_damage, single_use=True)
supposed_wall = HiddenObstacle()
```

### Règles publiques du générateur

Plus une déterminisation respecte ces règles, plus elle est réaliste. Elles sont publiques :
les utiliser n'est pas tricher.

- Les cases (impair, impair) sont des **salles**, toujours praticables. Les cases (pair,
  pair) et le bord sont toujours des murs. Les autres cases sont des **passages**, ouverts ou non.
- Toutes les salles communiquent si l'on ignore les portes et les obstacles cachés.
- Le départ est dans un coin. La sortie est une salle, parmi les 20 % les plus éloignées du
  départ avant le percement des passages supplémentaires.
- Portes et obstacles cachés sont sur des passages. Chaque porte est obligatoire, et sa clé
  se trouve dans la région qui la précède.
- Aucun danger sur les quatre cases voisines du départ. Les ennemis commencent à une distance
  de Manhattan d'au moins 6 du départ.
- Les quantités de `rules` (`num_energy_traps`, `num_doors`...) sont **exactes**. Il reste donc
  `num_energy_traps` moins les pièges énergétiques déjà révélés, et ainsi de suite.
- Un trajet garanti existe avec un coût d'au plus `max_path_cost_ratio × initial_energy`.

Un objet ramassé disparaît des cases. Pour compter les bonus restants, additionne les
événements `BONUS_COLLECTED` au fil des observations reçues. Pour les clés, compte
l'inventaire et les portes ouvertes.

Le validateur du générateur est réutilisable pour rejeter un monde sans issue :

```python
from escape_mind.generation.maze_validator import find_cheapest_path

solution = find_cheapest_path(state)  # (coût, chemin), ou None si la sortie est inaccessible
```

Il part de la position actuelle et tient compte des clés possédées. Il coûte plusieurs
millisecondes : à utiliser une fois par déterminisation, pas à chaque simulation.

## 5. Simuler des transitions

```python
from escape_mind import available_actions, simulate_transition

action = rng.choice(available_actions(state))
simulated = simulate_transition(state, action, rng)

simulated.state       # NOUVEL état ; `state` n'a pas changé
simulated.reward
simulated.terminated, simulated.truncated
simulated.events
```

Le hasard (pièges probabilistes, ennemis) vient exclusivement du `rng` fourni. La même graine
redonne donc la même simulation, et la vraie partie n'est jamais perturbée.

### Copier un état et accélérer les rollouts

`state.copy()` crée une branche indépendante. Pendant un rollout, les états intermédiaires ne
servent à rien : `advance_in_place` évite de les copier.

```python
from escape_mind import GameStatus, advance_in_place

def random_rollout(state, rng):
    """Joue au hasard jusqu'à la fin, sur une copie."""
    current = state.copy()
    while not current.is_terminal:
        advance_in_place(current, rng.choice(available_actions(current)), rng)
    return 1.0 if current.status is GameStatus.VICTORY else 0.0

before = state.copy()
random_rollout(state, rng)
assert state == before
```

| Fonction | Modifie l'état reçu ? | Usage conseillé |
|---|---|---|
| `simulate_transition` | non | créer un nœud de l'arbre |
| `advance_in_place` | **oui** | rollout sur une copie |

## 6. Détecter la fin

- Partie réelle : `observation.is_terminal`, ou `result.terminated` / `result.truncated`.
- Simulation : `state.is_terminal`, puis `state.status` et `state.player.defeat_cause`.

Agir dans un état terminal lève `GameOverError`, et `available_actions` y renvoie `()`.

## 7. Personnaliser la récompense

La récompense par défaut vaut `0,5 × variation d'énergie / énergie maximale`, plus `+1` en cas
de victoire ou `-1` en cas de défaite (limite de tours comprise). Une victoire rapporte donc
toujours plus de 0,5 au total et une défaite au plus -1.

Pour la remplacer, il suffit d'une fonction recevant un `RewardContext`, qui ne contient que
des informations publiques :

```python
from escape_mind import RewardContext

def win_only(context: RewardContext) -> float:
    return 1.0 if context.status is GameStatus.VICTORY else 0.0

simulate_transition(state, Action.WAIT, rng, win_only)
custom_env = Environment(Difficulty.EASY, reward_fn=win_only)
```

## 8. Créer un agent

Squelette minimal (l'agent complet est dans `src/escape_mind/agents/mcts_agent.py`) :

```python
from escape_mind.agents.base_agent import BaseAgent
from escape_mind.agents.decision_report import ActionStats, DecisionReport

class MCTSAgent(BaseAgent):
    def __init__(self, seed=None):
        self._rng = Random(seed)
        self._report = None

    def start_episode(self):
        self._report = None  # oublier la partie précédente

    def choose_action(self, observation):
        # 1. construire N mondes compatibles avec l'observation
        # 2. lancer MCTS dans chacun avec simulate_transition / advance_in_place
        # 3. additionner les visites par action et garder la meilleure
        # 4. enregistrer self._report = DecisionReport(...)
        raise NotImplementedError

    @property
    def last_report(self):
        return self._report
```

Place la classe dans `src/escape_mind/agents/`, puis inscris une fabrique `graine -> agent` dans
le dictionnaire `AGENTS` de `src/escape_mind/agents/__init__.py`. Elle devient utilisable avec
`python main.py --agent <nom>`, avec ou sans `--headless`.

Deux méthodes facultatives de `BaseAgent` servent à l'interface : `observe` signale un tour joué
par quelqu'un d'autre (mode assisté), et `cancel` demande d'abréger une réflexion devenue inutile.

L'interface appelle `choose_action` dans un fil séparé : la fenêtre reste fluide pendant le
calcul. L'agent ne doit donc pas utiliser Pygame.

### Afficher le raisonnement

Si `last_report` renvoie un `DecisionReport`, l'interface dessine les chemins simulés et le
tableau des actions (touche `Tab` pour masquer). Toutes les valeurs doivent venir de vraies
simulations.

```python
report = DecisionReport(
    chosen_action=Action.MOVE_RIGHT,
    action_stats=(
        ActionStats(Action.MOVE_RIGHT, simulations=80, success_rate=0.6, mean_value=0.3),
        ActionStats(Action.INSPECT, simulations=20, success_rate=0.4, mean_value=0.1),
    ),
    determinizations=10,
    simulated_paths=((Position(1, 1), Position(1, 2)),),
)
assert report.total_simulations == 100
```

## 9. Évaluer l'agent

```python
from escape_mind.agents import RandomAgent
from escape_mind.experiments import run_episode

stats = [run_episode(Environment(Difficulty.EASY), RandomAgent(seed), seed) for seed in range(3)]
print(sum(episode.victory for episode in stats), "victoire(s)")
```

`export_stats(stats, "results/essai.csv")` enregistre les résultats en CSV ou en JSON. Compare
toujours les agents sur les mêmes graines.

## 10. Un piège classique : la valeur de l'inspection

Dans un monde déterminisé, l'état est entièrement connu de la simulation. Une politique qui
lit `state.entities` sait déjà où sont les pièges : `INSPECT` lui paraît alors toujours
inutile, puisque l'action coûte de l'énergie sans rien apprendre. Ce biais est connu sous le
nom de *strategy fusion*.

Quelques pistes à discuter avec l'encadrant :

- ne jamais lire les éléments `revealed=False` dans la politique de rollout ;
- partager un seul arbre entre les déterminisations, indexé par ce que l'agent peut observer
  (*Information Set MCTS*) ;
- évaluer l'inspection à part, par exemple selon le risque estimé des cases voisines.

`available_actions(state)` respecte déjà ce principe : un obstacle non révélé n'est pas exclu.

## 11. Public ou caché ?

| Public (dans l'observation) | Caché (jamais transmis à l'agent) |
|---|---|
| Position, énergie, inventaire, tour | `GameState` réel |
| Cases vues et objets découverts | Terrain et objets jamais vus |
| Règles et quantités exactes | Graine de la partie |
| Ennemis en vue, dernière position connue | Position actuelle des ennemis hors de vue |
| Pièges et obstacles révélés | Pièges et obstacles non révélés |
| Rythme d'une zone dangereuse déjà vue | Zones dangereuses jamais vues |

À respecter par tout agent :

- ne jamais passer l'objet `Environment` à l'agent, seulement l'observation ;
- ne jamais lire les attributs privés `_state`, `_rng` ou `_seed`. Python ne peut pas
  l'interdire techniquement : c'est une convention, indispensable à la validité des résultats ;
- ne jamais appeler `generate_state` avec la graine de la vraie partie.
