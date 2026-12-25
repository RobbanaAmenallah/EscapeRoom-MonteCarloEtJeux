# ESCAPE MIND

Jeu de réflexion et d'aventure en Python : un personnage doit s'échapper d'un labyrinthe qu'il ne
découvre que peu à peu, en gérant son énergie, ses clés et des dangers invisibles.

Projet universitaire encadré par M. Tristan Casnave. À terme, une intelligence artificielle jouera
grâce à Monte Carlo Tree Search (MCTS) avec déterminisations. Ce dépôt contient la **partie 1** : le
jeu et son environnement de simulation.

## Objectifs

- Proposer un jeu complet et agréable, jouable au clavier.
- Fournir un moteur sans interface, rapide et reproductible, pour des milliers de simulations.
- Garantir qu'un agent ne reçoit jamais d'information cachée.

## Fonctionnalités

- Labyrinthes procéduraux, toujours terminables et reproductibles avec une graine.
- Trois niveaux : Facile (11 × 11), Moyen (17 × 17), Difficile (23 × 23).
- Clés, portes, trois types de pièges, obstacles cachés, zones dangereuses, bonus et ennemis.
- Brouillard de guerre avec ligne de vue et mémoire des cases explorées.
- Interface Pygame redimensionnable : menu, aide, pause, journal, écrans de fin.
- Mode sans interface, statistiques et export CSV ou JSON.

## Technologies

Python 3.11 ou supérieur, Pygame pour l'interface, Pytest pour les tests. Le moteur n'utilise que la
bibliothèque standard.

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
| `--agent random` | regarder jouer l'agent aléatoire de test |
| `--no-dynamics` | sans ennemis ni zones dangereuses |
| `--headless --episodes 100 --export results/essai.csv` | parties automatiques sans interface |

## Commandes

| Touche | Action |
|---|---|
| Flèches, ZQSD ou WASD | se déplacer |
| E | inspecter les environs |
| Espace | attendre un tour |
| Échap | pause |
| Tab | afficher ou masquer les données de l'IA, quand il y en a |

Une pression correspond à un tour. Se cogner contre un mur consomme aussi un tour et 1 point d'énergie.

## Architecture

```text
main.py               lancement du jeu et des expériences
src/escape_mind/
  config.py           toutes les valeurs réglables
  core/               règles, états, observations, environnement
  entities/           clés, portes, pièges, ennemis...
  generation/         labyrinthes procéduraux et validation
  agents/             contrat des agents et agent aléatoire de test
  ui/                 interface Pygame
tests/                tests Pytest
benchmarks/           mesure de performance
docs/                 documentation détaillée
```

- [Architecture](docs/ARCHITECTURE.md) : responsabilités et choix de conception.
- [Règles du jeu](docs/GAME_RULES.md) : coûts, ordre de résolution, visibilité.
- [Intégration de l'IA](docs/AI_INTEGRATION.md) : guide de la partie 2.

## Tests et performances

```powershell
.venv\Scripts\python -m pytest
```

```powershell
.venv\Scripts\python benchmarks\benchmark_simulation.py
```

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

**Terminé (partie 1)** : moteur, génération et validation, observabilité partielle, API de simulation,
interface graphique, agent aléatoire de test, statistiques, tests et documentation.

**Prévu (partie 2)** : génération des déterminisations, agent MCTS, activation du « Mode IA » et
affichage de ses vraies statistiques. La couche graphique existe déjà, mais reste vide tant qu'aucun
agent ne publie de données.
