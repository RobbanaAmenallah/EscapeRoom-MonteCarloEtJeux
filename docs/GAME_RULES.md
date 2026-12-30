# Règles du jeu

Toutes les valeurs sont réglables dans `src/escape_mind/config.py`.

## But

Atteindre la sortie avec au moins 1 point d'énergie. La partie est perdue si l'énergie tombe à
zéro ou si la limite de tours est atteinte.

## Niveaux

| | Facile | Moyen | Difficile |
|---|---|---|---|
| Dimensions | 11 × 11 | 17 × 17 | 23 × 23 |
| Énergie initiale et maximale | 100 | 150 | 220 |
| Limite de tours | 200 | 300 | 450 |
| Portes et clés | 1 | 2 | 3 |
| Pièges énergétiques / probabilistes / à usage unique | 1 / 1 / 1 | 2 / 2 / 2 | 4 / 4 / 3 |
| Obstacles cachés | 1 | 3 | 5 |
| Zones dangereuses | 1 | 2 | 4 |
| Bonus d'énergie | 2 | 3 | 5 |
| Ennemis | 0 | 1 | 2 |

Avec ces valeurs, l'énergie s'épuise toujours avant la limite de tours, même en ramassant tous les
bonus. La limite protège les configurations personnalisées, par exemple si attendre devient gratuit.

## Difficulté adaptative

Deux victoires de suite font monter d'un niveau, deux défaites de suite en font descendre. Seules comptent les
parties terminées par un humain seul : ni l'IA, ni le mode assisté, ni le duel. La progression repart du niveau
affiché dans le menu et n'est pas conservée après la fermeture du jeu.

## Mode « Trois portes »

Une grille de 15 × 21 cases, 70 points d'énergie, ni ennemi, ni zone, ni bonus, ni obstacle caché.

- **Le plan est connu** dès le départ : couloirs, portes, clé et sortie. Les huit pièges, eux, sont cachés.
- **Un seul choix** : franchir une porte condamne définitivement les deux autres.

| Porte | Passage | Pièges |
|---|---|---|
| A | raccourci | chacun s'y trouve avec 70 % de chances |
| B | long détour | sinon, il est ici |
| C | longueur moyenne, mais il faut d'abord aller chercher la clé | aucun |

Les longueurs et la distance de la clé changent à chaque partie. Aller chercher la clé peut donc coûter plus
d'énergie que le personnage n'en a. Le générateur garantit qu'au moins une porte mène à la sortie en consommant
au plus 95 % de l'énergie, même si tous les pièges rencontrés se déclenchent.

Sur 100 parties, prendre toujours la même porte réussit 77 fois avec A, 73 avec B et 57 avec C : aucune n'est
toujours la bonne.

## Actions

| Action | Coût | Effet |
|---|---|---|
| Déplacement (4 directions) | 1 | avance d'une case |
| Déplacement bloqué | 1 | reste sur place, le tour est consommé |
| `INSPECT` | 1 | révèle pièges et obstacles à une case ou moins, diagonales comprises, s'ils sont en vue |
| `WAIT` | 1 | laisse passer un tour |

Une action inconnue lève une erreur sans modifier la partie. Après la fin, il faut appeler
`reset()`.

## Ordre de résolution d'un tour

1. Le compteur de tours augmente.
2. Déplacement (avec ouverture éventuelle d'une porte), inspection ou attente.
3. Collecte de la clé ou du bonus de la case d'arrivée.
4. Piège de la case d'arrivée.
5. Ennemis, puis zone dangereuse.
6. Coût énergétique de l'action.
7. Fin de partie : **défaite** si l'énergie est à zéro ou moins, sinon **victoire** sur la
   sortie, sinon arrêt si la limite de tours est atteinte.

Conséquences : arriver sur la sortie avec son dernier point d'énergie est une défaite, et un
bonus est plafonné *avant* de payer le déplacement.

## Éléments

**Clés et portes.** Une clé est ramassée en entrant dans sa case. Se déplacer vers une porte
verrouillée avec la bonne clé l'ouvre, consomme la clé et fait entrer dans la case, en un seul
tour. Une porte ouverte le reste.

**Pièges.** Ils se déclenchent en *entrant* dans la case, pas en y attendant.

| Piège | Dégâts | Particularité |
|---|---|---|
| Énergétique | 8 | se déclenche à chaque entrée |
| Probabiliste | 12 | une chance sur deux à chaque entrée |
| À usage unique | 15 | désarmé après le premier déclenchement |

Un piège est invisible avant son déclenchement ou son inspection. Un piège probabiliste qui ne se
déclenche pas reste caché et **aucun message ne le signale**.

**Obstacles cachés.** Ils ressemblent à du sol mais bloquent le passage. Une tentative de passage
ou une inspection les révèle.

**Bonus.** +20 énergie, sans dépasser le maximum. Il est consommé même si le gain est réduit.

**Zones dangereuses.** Visibles dès qu'elles sont en vue. Elles sont actives 3 tours sur 6 et
infligent 6 points à chaque tour actif passé dessus, attente comprise. Une zone est active au tour
`t` si `(t + phase) % 6 < 3`. Sa phase est connue dès qu'on la voit.

**Ennemis (spectres).** Après l'action du joueur, chaque spectre, dans un ordre fixe :

1. s'il est étourdi, attend ;
2. s'il est sur la case du joueur, le frappe (10 points) ;
3. sinon avance d'une case : vers le joueur s'il le voit à 3 cases ou moins (distance de
   Manhattan), au hasard dans le cas contraire. S'il atteint le joueur, il le frappe.

Après un coup, il est étourdi pendant 4 tours. Les spectres ne traversent ni les murs, ni les portes
verrouillées, ni les obstacles cachés, ni un autre spectre. Les pièges ne les affectent pas.

## Visibilité

- Le personnage voit dans un carré de rayon 2, si la ligne de vue est dégagée.
- Les murs et les portes verrouillées arrêtent le regard. On ne voit pas en diagonale entre deux
  murs qui se touchent par un coin.
- Un obstacle caché n'arrête pas le regard, pour ne pas trahir sa présence.
- Une case est inconnue, visible ou mémorisée. Une case mémorisée garde son dernier aspect observé.
- Un ennemi perdu de vue reste affiché à sa dernière position connue, jusqu'à ce que cette case soit
  revue vide.

## Hasard et reproductibilité

Une même graine et les mêmes actions donnent exactement la même partie. Trois flux aléatoires sont
indépendants : la génération, le déroulement réel et chaque simulation.

## Garanties du générateur

- Départ et sortie distincts, au plus un élément fixe par case, aucun danger à côté du départ.
- Chaque clé est accessible avant sa porte.
- Il existe un trajet coûtant au plus 70 % de l'énergie initiale, en supposant que tous les pièges
  rencontrés se déclenchent, que toutes les zones traversées sont actives et sans aucun bonus.

Cette garantie ne couvre pas les ennemis, dont les déplacements dépendent du hasard. Trouver ce
trajet malgré le brouillard reste le défi du joueur.
