# Architecture

## Vue d'ensemble

```text
 clavier ─┐                                       ┌─▶ ui/ (Pygame)
          ├─Action─▶ Environment ──Observation────┤
 agent  ──┘              │                        └─▶ agents/
                         │ état réel privé
                         ▼
                core/transition.py ◀── simulations de l'IA, sur des états hypothétiques
```

Trois principes guident le projet :

1. **Un seul jeu de règles.** `advance_in_place` est la seule fonction qui fait évoluer un monde. La
   partie réelle et les simulations l'utilisent toutes les deux.
2. **`GameState` n'est pas `Observation`.** Le premier contient tout, la seconde uniquement ce que le
   joueur sait. L'interface et les agents ne reçoivent que la seconde.
3. **Les dépendances vont dans un seul sens.** `ui` connaît le moteur ; le moteur ignore `ui` et
   n'importe jamais Pygame. Un test le vérifie.

## Modules

| Module | Responsabilité |
|---|---|
| `config.py` | toutes les valeurs réglables, les trois niveaux et le mode « Trois portes » |
| `progression.py` | difficulté adaptative, sans dépendance à l'interface |
| **`experiments/`** | |
| `episodes.py` | parties automatiques simples, export CSV et JSON (`python main.py --headless`) |
| `metrics.py`, `benchmark.py` | mesures détaillées, résumés, exécution en parallèle |
| `comparison.py`, `plots.py` | expériences prêtes à lancer et graphiques |
| **`core/`** | |
| `enums.py`, `position.py`, `actions.py`, `errors.py`, `events.py` | vocabulaire commun |
| `maze.py` | terrain immuable |
| `player.py` | personnage et ressources |
| `game_state.py` | monde complet et copie rapide |
| `transition.py` | règles du jeu, `simulate_transition`, `available_actions` |
| `visibility.py` | ligne de vue |
| `observation.py` | mémoire du joueur et observations publiques |
| `reward.py` | récompense par défaut et type des récompenses personnalisées |
| `hypothetical.py` | assemblage et vérification d'un monde proposé par l'IA |
| `environment.py` | partie réelle : `reset`, `step`, observation |
| **`entities/`** | clés, bonus, portes, pièges, obstacles, zones, ennemis (tous immuables) |
| **`generation/`** | |
| `maze_generator.py` | labyrinthes procéduraux |
| `three_doors.py` | disposition et règles publiques du mode « Trois portes » |
| `maze_validator.py` | contrôle et recherche du trajet le moins coûteux |
| `scenario.py` | petits mondes dessinés en texte, pour les tests |
| **`agents/`** | contrat `BaseAgent`, agents aléatoire, heuristique et à simulations (`mcts`, `flat`, `ismcts`), `DecisionReport`, registre `AGENTS` |
| **`ai/`** | croyances, déterminisations et MCTS : voir [AI_ALGORITHM.md](AI_ALGORITHM.md) |
| **`ui/`** | |
| `app.py` | fenêtre, boucle principale, navigation |
| `menu.py`, `screens.py` | menu, aide, partie, pause et fin |
| `renderer.py`, `hud.py`, `ai_overlay.py` | labyrinthe, panneau latéral, raisonnement de l'IA |
| `duel.py` | comparaison humain contre IA |
| `sprites.py`, `theme.py`, `widgets.py`, `controls.py`, `messages.py` | dessins, couleurs, boutons, touches, textes |

## Déroulement d'un tour

1. L'interface ou l'agent choisit une `Action`.
2. `Environment.step` appelle `simulate_transition` sur l'état réel, avec le générateur aléatoire de la
   partie.
3. `PlayerMemory` enregistre ce qui est maintenant visible.
4. Une nouvelle `Observation` immuable est publiée dans un `StepResult`.

## Choix de conception

**Copies rapides.** Le labyrinthe, la configuration, les entités et les ennemis sont immuables.
`GameState.copy` ne duplique donc que le personnage et un petit dictionnaire. Révéler un piège remplace
l'objet au lieu de le modifier, ce qui rend les branches de simulation indépendantes.

**Une entité fixe par case.** Les entités sont rangées dans un dictionnaire `Position -> Entity` : deux
objets ne peuvent pas occuper la même case. Les ennemis, mobiles, sont stockés à part.

**Pas de fuite indirecte.** Les actions tentables sont calculées depuis la mémoire du joueur, jamais
depuis l'état réel. Un piège raté ne produit pas d'événement. Les tests comparent des mondes qui ne
diffèrent que par des éléments cachés et exigent des observations identiques.

**Génération par construction, puis vérification.** Les portes coupent l'unique chemin du labyrinthe
parfait, et les passages supplémentaires restent à l'intérieur d'une région. Aucune porte n'est donc
contournable, et chaque clé est placée avant la sienne. Le validateur contrôle ensuite le résultat
sans dépendre de cette construction.

**Validation.** Dijkstra explore les nœuds (case, clés ramassées, portes ouvertes), car un même endroit
n'offre pas les mêmes possibilités avec ou sans clé.

**Interface au tour par tour.** `GameScreen._play` est le seul endroit où l'interface fait avancer la
partie. Les animations ne modifient que l'affichage. Un agent réfléchit dans un fil séparé pour ne pas
figer la fenêtre. Chaque calcul est lié à l'observation dont il est parti : si le joueur a agi ou quitté la
partie entre-temps, le résultat est ignoré.

**L'IA ne connaît que le contrat public.** `ai/` et `agents/` n'importent ni `Environment` ni `generate_state`, et
la graine qu'ils reçoivent est dérivée de celle du labyrinthe sans permettre de la retrouver. Des tests
le vérifient.

**Duel.** L'humain joue, puis l'IA repart de zéro sur la même graine. Le labyrinthe et la suite de nombres
aléatoires de la partie sont identiques, mais deux joueurs qui agissent différemment ne consomment pas ces
nombres aux mêmes moments : les tirages de pièges et d'ennemis peuvent donc différer.

## Étendre le jeu

- **Nouvelle porte** : ajouter une variante de `Door` qui redéfinit `can_open`.
- **Nouvel élément** : créer une dataclass immuable dans `entities/`, l'ajouter au type `Entity`, la traiter
  dans `transition.py`, puis la dessiner dans `sprites.py`. S'il peut être caché, il faut aussi compléter
  `known_entity` dans `observation.py`.
- **Nouvel agent** : hériter de `BaseAgent` et l'inscrire dans `AGENTS`.
