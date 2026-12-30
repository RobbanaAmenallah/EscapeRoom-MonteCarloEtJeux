# ESCAPE MIND

Jeu de réflexion et d'aventure en Python : un personnage doit s'échapper d'un labyrinthe qu'il ne
découvre que peu à peu, en gérant son énergie, ses clés et des dangers invisibles.

Projet universitaire encadré par M. Tristan Cazenave. Une intelligence artificielle joue grâce à Monte
Carlo Tree Search (MCTS) avec déterminisations : elle imagine plusieurs labyrinthes compatibles avec ce
qu'elle a vu, y simule des parties, puis choisit son action.

## Objectifs

- Proposer un jeu complet et agréable, jouable au clavier.
- Fournir un moteur sans interface, rapide et reproductible, pour des milliers de simulations.
- Garantir qu'un agent ne reçoit jamais d'information cachée.
- Prendre de bonnes décisions malgré l'incertitude, et montrer comment elles sont prises.

## Fonctionnalités

- Labyrinthes procéduraux, toujours terminables et reproductibles avec une graine.
- Trois niveaux : Facile (11 × 11), Moyen (17 × 17), Difficile (23 × 23), et une difficulté adaptative qui suit
  les réussites du joueur.
- Mode « Trois portes » : raccourci piégé, détour plus sûr ou passage à clé, un seul choix possible.
- Clés, portes, trois types de pièges, obstacles cachés, zones dangereuses, bonus et ennemis.
- Brouillard de guerre avec ligne de vue et mémoire des cases explorées.
- Interface Pygame redimensionnable : menu, aide, pause, journal, écrans de fin.
- Quatre modes : humain, IA automatique, IA assistée (conseils à la demande), humain contre IA.
- Panneau expliquant chaque décision de l'IA et tous les futurs imaginés sur la carte, une couleur par action.
- Trois recherches comparables : MCTS par monde, Monte Carlo à plat et *Information Set MCTS*.
- Mode sans interface, expériences reproductibles, export CSV et graphiques.

## Technologies

Python 3.11 ou supérieur, Pygame pour l'interface, Pytest pour les tests, Matplotlib pour les graphiques. Le
moteur et l'IA n'utilisent que la bibliothèque standard : MCTS est écrit à la main.

## Installation

Windows (PowerShell) :

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Linux et macOS :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Lancement

Les commandes suivantes sont pour Windows. Sous Linux et macOS, remplacez `.venv\Scripts\python` par
`.venv/bin/python`.

```powershell
.venv\Scripts\python main.py
```

| Options | Effet |
|---|---|
| `--difficulty hard --seed 42` | partie directe, reproductible |
| `--agent mcts --profile standard` | regarder jouer l'IA (`rapide`, `standard` ou `avance`) |
| `--agent flat`, `--agent ismcts` | Monte Carlo à plat, *Information Set MCTS* |
| `--agent heuristic`, `--agent random` | regarder jouer un agent de référence |
| `--difficulty three_doors` | mode « Trois portes » (se combine avec les autres options) |
| `--adaptive` | niveau qui suit vos réussites |
| `--assisted` | jouer en demandant conseil à l'IA |
| `--duel` | humain puis IA sur le même labyrinthe |
| `--no-dynamics` | sans ennemis ni zones dangereuses |
| `--headless --agent heuristic --episodes 100 --export results/essai.csv` | parties automatiques sans interface |

## Commandes

| Touche | Action |
|---|---|
| Flèches, ZQSD ou WASD | se déplacer |
| E | inspecter les environs |
| Espace | attendre un tour |
| Échap | pause |
| H | demander conseil à l'IA (mode assisté) |
| Tab | afficher ou masquer le raisonnement de l'IA |
| F | futurs affichés : toutes les directions, puis chaque action seule |

Une pression correspond à un tour. Se cogner contre un mur consomme aussi un tour et 1 point d'énergie.

## Architecture

```text
main.py               lancement du jeu et des expériences
src/escape_mind/
  config.py           toutes les valeurs réglables
  progression.py      difficulté adaptative
  core/               règles, états, observations, environnement
  entities/           clés, portes, pièges, ennemis...
  generation/         labyrinthes procéduraux et validation
  agents/             agents aléatoire, heuristique et à simulations
  ai/                 croyances, déterminisations, MCTS, Monte Carlo à plat, ISMCTS
  experiments/        expériences, mesures, graphiques
  ui/                 interface Pygame
tests/                tests Pytest
benchmarks/           mesure de performance
docs/                 documentation détaillée
```

- [Architecture](docs/ARCHITECTURE.md) : responsabilités et choix de conception.
- [Règles du jeu](docs/GAME_RULES.md) : coûts, ordre de résolution, visibilité.
- [Algorithme de l'IA](docs/AI_ALGORITHM.md) : MCTS, simulations, décision.
- [Déterminisations](docs/DETERMINIZATION.md) : comment l'IA imagine l'inconnu.
- [Résultats expérimentaux](docs/EXPERIMENTAL_RESULTS.md) : protocole, mesures, analyse.
- [Intégration de l'IA](docs/AI_INTEGRATION.md) : contrat pour écrire un autre agent.

## Tests et performances

```powershell
.venv\Scripts\python -m pytest
```

```powershell
.venv\Scripts\python benchmarks\benchmark_simulation.py
```

Portes choisies par chaque agent dans le mode « Trois portes » :

```powershell
.venv\Scripts\python benchmarks\three_doors_choices.py --games 100
```

### Expériences

Lister les expériences, puis en lancer une et tracer ses graphiques :

```powershell
$env:PYTHONPATH = "src"
```

```powershell
.venv\Scripts\python -m escape_mind.experiments.comparison --list
```

```powershell
.venv\Scripts\python -m escape_mind.experiments.comparison agents --games 10 --workers 4
```

```powershell
.venv\Scripts\python -m escape_mind.experiments.plots
```

Les fichiers arrivent dans `results/ia`. Ceux de la documentation sont dans `docs/resultats`.

### Vitesse du moteur

Mesure du 24 décembre 2026 (Python 3.12.8, Windows, 50 000 transitions aléatoires par valeur pour les
deux premières colonnes, 1 000 tours pour la dernière) :

| Niveau | `simulate_transition` | `advance_in_place` | `Environment.step` |
|---|---|---|---|
| Facile | 74 839 /s | 143 129 /s | 4 636 /s |
| Moyen | 49 905 /s | 79 284 /s | 3 753 /s |
| Difficile | 44 015 /s | 64 480 /s | 3 377 /s |

Ces valeurs dépendent de la machine et de sa charge : sur le même ordinateur, d'autres mesures ont été
environ deux fois plus basses. `Environment.step` est plus lent car il construit l'observation
complète ; les simulations n'en ont pas besoin.

## Répartition du travail

| Partie | Contenu | Responsable |
|---|---|---|
| 1 | jeu, environnement, interface | Robbana Amenallah |
| 2 | déterminisations, MCTS, évaluation de l'IA | Ikram Saidane |

## État d'avancement

Les deux parties sont terminées : moteur, interface, déterminisations, MCTS, agents de référence, expériences,
tests et documentation. Limites et pistes d'amélioration :
[résultats expérimentaux](docs/EXPERIMENTAL_RESULTS.md).
