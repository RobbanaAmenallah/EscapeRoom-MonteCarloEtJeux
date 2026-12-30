# Algorithme de l'IA

L'agent principal combine des **déterminisations** et **Monte Carlo Tree Search** (MCTS), écrit à la main. La
génération des mondes est décrite dans [DETERMINIZATION.md](DETERMINIZATION.md).

## 1. Une décision

```text
observation ─▶ BeliefState ─▶ K mondes compatibles ─▶ un arbre MCTS par monde
                                                              │
        action ◀─ test d'écart ◀─ moyenne des valeurs ◀───────┘
```

1. mettre à jour les connaissances ;
2. garder les mondes non réfutés et compléter jusqu'à K ;
3. lancer une recherche indépendante dans chacun ;
4. moyenner la valeur de chaque action ;
5. comparer la meilleure à l'action de référence, puis jouer. Tout recommence au tour suivant.

| Module (`ai/`) | Rôle |
|---|---|
| `config.py` | tous les réglages et les profils |
| `belief_state.py`, `sampler.py`, `determinization.py` | connaissances et mondes |
| `mcts_node.py`, `mcts.py` | arbre et quatre étapes |
| `rollout.py`, `explorer.py`, `evaluation.py` | simulation et évaluation |
| `world_view.py` | champ de vision et distances, mis en cache par monde |
| `flat_monte_carlo.py` | variante sans arbre |
| `information_set.py` | variante à arbre commun |
| `aggregation.py` | moyenne, vote, prudence, test d'écart |

`agents/mcts_agent.py` les assemble et publie un `DecisionReport`.

## 2. Les quatre étapes (`MCTS._iterate`)

**Sélection.** Depuis la racine, on suit l'action qui maximise UCT tant que toutes ont été essayées :

```text
UCT(a) = Q(a) + C · √( ln N / n(a) )
```

`Q(a)` est la récompense moyenne ramenée dans [0, 1], `N` le nombre de visites du nœud, `n(a)` celui de l'action.
Le premier terme exploite, le second explore. Une action sans visite est prioritaire, ce qui évite aussi la
division par zéro. À égalité, la première essayée gagne ; cet ordre dépend de la graine, donc se reproduit.

**Expansion.** Une action jamais essayée est jouée avec `simulate_transition`, et un nœud est créé. À la racine, les
actions viennent de l'observation réelle : foncer dans un obstacle supposé reste possible.

**Simulation.** La partie continue avec une politique rapide (section 4).

**Rétropropagation.** De la feuille à la racine, `G = r + γ·G`. Chaque nœud cumule la récompense *future* obtenue
depuis lui. Il n'y a pas d'adversaire : le signe n'est jamais inversé.

## 3. Événements aléatoires

Une action peut avoir plusieurs issues (piège probabiliste, ennemis). L'arbre alterne donc nœuds de décision
(`MCTSNode`) et actions (`ActionEdge`), chaque action ayant un successeur par issue.

À **chaque** passage, la transition est retirée au sort avec le moteur, puis on descend dans le nœud de l'issue
obtenue. Les fréquences suivent donc le vrai modèle. Un test le vérifie sur un piège mortel une fois sur deux.

Les ennemis lointains créeraient une issue nouvelle à presque chaque passage. Pour une même issue publique
(événements, énergie), au plus 8 positions d'ennemis sont conservées. C'est une approximation, limitée aux ennemis.

## 4. Politiques de simulation

| Politique | Choix de l'action | Usage |
|---|---|---|
| `random` | uniforme parmi les actions tentables | référence expérimentale |
| `heuristic` | explore selon ce que le personnage *simulé* a vu | par défaut |
| `informed` | suit le trajet minimal du monde supposé | mesurer l'effet d'une information que le joueur n'a pas |

La politique heuristique vise la sortie si elle est vue, sinon le meilleur compromis distance/intérêt parmi clé,
porte ouvrable, bonus utile et frontière de l'inconnu. Elle contourne les pièges révélés, laisse s'éteindre une
zone dangereuse, et tombe dans les pièges non révélés, comme un vrai joueur. L'agent heuristique utilise la même :
la comparaison des deux mesure l'apport de la recherche.

Son premier objectif ne peut pas annuler le dernier déplacement de l'arbre. Sans cela, essayer une nouvelle
direction serait toujours suivi d'un demi-tour et ne vaudrait jamais rien.

Une simulation interrompue par `rollout_depth` n'est pas une défaite. Sa valeur est estimée en comparant l'énergie
restante au double du trajet restant *dans le monde supposé* (`evaluation.py`). C'est une règle simple, non calibrée.

## 5. Récompense

Celle du moteur est conservée : `0,5 × variation d'énergie / énergie maximale`, `+1` pour une victoire, `−1` pour une
défaite. Un retour non actualisé reste entre −1,5 et 1,5 ; seul UCT le ramène dans [0, 1].

- Il n'y a **pas de pénalité par action** : le coût est déjà dans la variation d'énergie.
- Il n'y a **pas de prime d'exploration** : elle risquerait de rendre l'errance rentable.
- **γ = 1** par défaut. Avec γ < 1 et une valeur attendue négative, retarder la défaite la rend moins mauvaise :
  l'agent préfère attendre. L'énergie borne déjà la durée d'une partie, donc l'actualisation est inutile.
  Les parties d'évaluation ne montrent toutefois pas d'effet significatif de ce choix une fois le test d'écart actif.

## 6. Agrégation et décision

Les mondes ont le même poids : `Q(a) = (1/K) Σ Qⱼ(a)`. Une valeur absente n'est jamais remplacée par zéro ; si le
budget n'a pas suffi, seules les actions essayées dans le plus grand nombre de mondes sont comparées. Le vote
majoritaire et une variante prudente (moyenne − 0,5 × écart-type) sont disponibles pour comparaison.

**Test d'écart.** Gaspiller un tour ne coûte qu'environ 0,003, bien moins que la variation d'un monde à l'autre.
Jouer toujours la meilleure moyenne produit donc des allers-retours : chaque pas est presque optimal, l'ensemble ne
l'est pas. L'agent part de l'action heuristique et ne s'en écarte que si le gain est net *dans les mêmes mondes* :

```text
dⱼ = Qⱼ(meilleure) − Qⱼ(référence)        écart retenu si  moyenne(d) > seuil × écart-type(d) / √K
```

C'est un ajout à PIMC, pas une de ses composantes. `switch_threshold=None` le désactive ; son effet est mesuré
dans [EXPERIMENTAL_RESULTS.md](EXPERIMENTAL_RESULTS.md).

## 7. Budget et coût

Coût d'une décision ≈ K × itérations × longueur d'un rollout, plus la création des mondes manquants. La mémoire est
bornée par `max_nodes_per_world`.

| Profil | Mondes × simulations | Durée moyenne d'une décision | Limite dans l'interface |
|---|---:|---:|---:|
| rapide | 10 × 6 | 0,6 s | 0,7 s |
| standard | 30 × 6 | 2,0 s | 2 s |
| avancé | 60 × 12 | 4,5 s | 6 s |

Durées mesurées en début de partie de niveau moyen (5 à 20 décisions), sur un ordinateur portable Intel i7-1255U ; elles
baissent ensuite, car les simulations raccourcissent. Les valeurs initiales du projet étaient 5 × 50, 15 × 100 et 30 × 300 :
à cette vitesse, le profil avancé aurait demandé près d'une minute par décision.

- **Budget fixe** (`time_budget_ms=None`) : reproductible, utilisé pour les expériences.
- **Budget de temps** : utilisé par l'interface, partagé équitablement entre les mondes. Le nombre réel de simulations
  est affiché ; il dépend de la machine, donc la partie n'est pas reproductible.
- **Repli** : si rien n'a pu être simulé, l'agent joue l'action heuristique et le signale.

## 8. Limites

- **Strategy fusion** : dans un monde, l'arbre exploite des pièges supposés que le joueur ne connaît pas encore.
- **Dépendance à la politique de simulation** : une bonne idée que l'heuristique ne sait pas poursuivre est mal évaluée.
- **Test d'écart prudent** : il évite des erreurs, mais fait aussi manquer de petits gains réels.
- **Pas de garantie** : une valeur moyenne élevée n'assure pas la victoire.

- **Gaspillage sans risque** : dans un couloir sûr, l'arbre explore aussi des suites inutiles, qui font baisser la
  moyenne de la bonne action. L'agent attend ou inspecte alors sans raison (mesuré en mode « Trois portes »).

## 9. Deux variantes de la recherche

`MCTSConfig.search` choisit la recherche. Mondes, simulations, agrégation et test d'écart restent identiques :
seul l'arbre change, ce qui rend la comparaison équitable.

| `search` | Agent | Principe |
|---|---|---|
| `tree` | `mcts` | un arbre par monde (PIMC), décrit ci-dessus |
| `flat` | `flat` | aucun arbre : le budget est réparti également entre les actions possibles maintenant |
| `information_set` | `ismcts` | un seul arbre, partagé par tous les mondes |

**Information Set MCTS.** Un nœud ne représente plus un état, mais tout ce que le personnage a *perçu* depuis la
décision : événements, énergie, cases, éléments et ennemis en vue. Deux mondes qui donnent les mêmes observations
partagent le même nœud et y jouent la même action : l'arbre ne peut plus éviter un piège que le joueur ne connaît
pas. Cela supprime la strategy fusion dans l'arbre.

C'est la variante *single observer* de Cowling, Powley et Whitehouse (2012), avec deux différences : les mondes sont
parcourus à tour de rôle, et chaque action de la racine est d'abord essayée dans chaque monde, pour que le test
d'écart compare les actions sur les mêmes mondes.

**Futurs affichés.** `DecisionReport.futures` contient chaque simulation : première action, cases parcourues, issue.
L'interface les additionne passage par passage, sans rien inventer.
