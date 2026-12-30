# Déterminisations

## 1. Un problème à information imparfaite

Le personnage voit à deux cases. Il ignore le plan du labyrinthe, la position de la sortie et des clés, et
ne voit jamais un piège ou un obstacle caché avant de le déclencher ou de l'inspecter. Il doit pourtant
choisir une action.

| | État réel (`GameState`) | Observation (`Observation`) |
|---|---|---|
| Contenu | tout le labyrinthe, pièges compris | cases vues, éléments découverts, énergie, clés |
| Qui y accède | `Environment`, en privé | le joueur, l'interface et les agents |
| Règles et quantités | oui | oui : elles sont publiques (« il y a 2 pièges énergétiques ») |

Une **déterminisation** est un monde complet *inventé*, compatible avec tout ce que l'agent sait. MCTS, qui a
besoin d'un état complet pour simuler, travaille uniquement sur ces mondes.

## 2. Exemple

Le personnage `S` voit un couloir et une bifurcation. `·` est inconnu.

```text
Observation          Monde 1              Monde 2              Monde 3
#######              #######              #######              #######
#S..···              #S.^..#              #S....#              #S..#E#
#.#····              #.#.#.#              #.###O#              #.#.#.#
#..····              #...#E#              #....E#              #.....#
#######              #######              #######              #######
                     piège dans le        couloir libre, mais  la sortie est
                     couloir du haut      obstacle caché       ailleurs
```

Les trois mondes respectent les cases vues. Aucun n'est « le vrai » : si une action est bonne dans la plupart
d'entre eux, elle a des chances d'être bonne en réalité.

## 3. Ce que l'agent sait : `BeliefState`

L'observation contient déjà la carte mémorisée. `BeliefState` ajoute ce qui ne se lit que dans la succession
des tours : bonus et clés ramassés (et où), traversées sans incident, dernières positions des ennemis.

| Certitude d'une case | Situation | Peut encore cacher |
|---|---|---|
| `CERTAIN` | mur, départ, sortie, élément découvert, case inspectée | rien |
| `MAY_HIDE_TRAP` | déjà traversée | un piège probabiliste qui a raté |
| `MAY_HIDE_ANYTHING` | vue de loin | piège ou obstacle |
| `UNKNOWN` | jamais vue | tout |

Une case explorée n'est donc **pas** considérée comme sûre. La position d'un ennemi hors de vue est une
information ancienne, datée, et non une certitude.

## 4. Tirage d'un monde

`ai/sampler.py` reprend les étapes du générateur public, en partant de ce qui est connu :

1. **Plan** : Recursive Backtracking qui conserve les murs et passages vus et complète le reste.
2. **Sortie** : si elle est inconnue, une salle jamais vue, parmi les 20 % les plus éloignées, derrière toutes les
   portes connues.
3. **Portes** : les manquantes sont réparties sur le chemin principal, selon l'espacement du générateur.
4. **Boucles** : le nombre exact de passages supplémentaires restants, sans contourner une porte.
5. **Clés** : dans la région qui précède leur porte, dans une case jamais vue (une clé est visible).
6. **Obstacles** : dans des passages ni traversés ni inspectés, sans isoler un élément essentiel.
7. **Bonus, zones, pièges** : le nombre exact restant, là où ils ont pu passer inaperçus.
8. **Ennemis** : à l'identique s'ils sont en vue ; sinon, marche aléatoire depuis leur dernière position connue.

Deux déductions sont propres à ce jeu :

- traverser une case sans dommage exclut les pièges énergétiques et à usage unique, qui se déclenchent toujours ;
- traverser *n* fois sans dommage rend un piège probabiliste (1 − p)ⁿ fois moins probable.

## 5. Validation

Un candidat est rejeté si :

- `find_inconsistencies` signale une contradiction avec l'observation ;
- le même monde, **ramené au tour 0**, n'aurait pas été accepté par le validateur du générateur.

Le second contrôle porte volontairement sur le début de la partie. Un monde où le joueur ne peut *plus* gagner,
parce qu'il a trop dépensé, est conservé : l'écarter ferait sous-estimer les risques.

La première moitié des tentatives suit strictement les règles. La seconde assouplit deux règles de placement
(éloignement de la sortie, espacement des portes), jamais les observations. S'il manque encore des mondes, la
liste est plus courte et le rapport l'indique ; sans aucun monde, l'agent joue l'action heuristique.

## 6. Conserver les mondes d'un tour à l'autre

Après chaque action, les mondes précédents sont confrontés à la nouvelle observation. Ceux qu'elle réfute sont
remplacés, les autres sont gardés et mis à jour. C'est un tirage par rejet étalé dans le temps. Un piège
probabiliste supposé sur la case où l'on vient d'entrer sans dommage est réfuté avec la probabilité p.

Les mondes restent indépendants *entre eux* : aucun n'influence le tirage d'un autre.

## 7. Qualité du tirage

La loi exacte des mondes sachant les observations n'est pas calculable simplement. Notre tirage en est une
**approximation**, pour quatre raisons : les boucles connues ne disent pas quel passage était « supplémentaire » ;
la sortie est tirée parmi les salles compatibles sans corriger leur nombre ; les bonus vont toujours d'abord dans
les culs-de-sac inconnus ; la marche des ennemis ignore leur poursuite.

Nous l'avons contrôlée sur 60 graines de réglage par ligne : la politique heuristique devrait réussir aussi
souvent dans les mondes imaginés que dans la vraie partie.

| Niveau, tour | Parties | Succès dans les mondes imaginés | Succès réel | Trajet restant imaginé | Trajet restant réel |
|---|---:|---:|---:|---:|---:|
| Facile, 0 | 60 | 99 % | 98 % | 29,5 | 32,0 |
| Facile, 20 | 60 | 100 % | 98 % | 20,0 | 21,6 |
| Facile, 50 | 30 | 99 % | 97 % | 10,5 | 10,7 |
| Moyen, 0 | 60 | 62 % | 63 % | 60,8 | 58,7 |
| Moyen, 20 | 60 | 57 % | 63 % | 54,0 | 53,7 |
| Moyen, 50 | 58 | 63 % | 62 % | 41,9 | 41,5 |

L'accord est bon en moyenne. Cela ne prouve pas que chaque détail de la loi soit correct. Le niveau Difficile
n'a pas été contrôlé ainsi.

### Mode « Trois portes »

Le plan étant connu, `ai/three_doors_sampler.py` n'imagine que la position des pièges, selon la règle publique :
70 % de chances d'être dans le raccourci, sinon dans le détour. Les déductions de la section 4 s'appliquent aussi :
une case inspectée est sûre, une case traversée sans dommage ne cache qu'un éventuel piège probabiliste.

## 8. Combinaison avec MCTS et limites

Une recherche indépendante est lancée dans chaque monde, puis les valeurs sont moyennées (*Perfect Information
Monte Carlo*, voir [AI_ALGORITHM.md](AI_ALGORITHM.md)).

- **Qualité des mondes** : une hypothèse absente des tirages n'est jamais prise en compte.
- **Coût** : il croît linéairement avec le nombre de mondes.
- **Strategy fusion** : dans un monde donné, l'arbre finit par « savoir » où sont ses pièges supposés et les
  évite, ce que le vrai joueur ne peut pas faire. La valeur de `INSPECT` est donc sous-estimée.
- **Aucune garantie** : une bonne moyenne n'exclut pas la défaite dans le vrai labyrinthe.
