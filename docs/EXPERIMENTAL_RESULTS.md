# Résultats expérimentaux

Tous les chiffres viennent de parties réellement jouées. Les données brutes (une ligne par partie) et les graphiques
sont dans [`resultats/`](resultats/).

**En bref**

- L'IA MCTS à plusieurs mondes **ne bat pas** l'agent heuristique : même taux de victoire aux niveaux facile et
  difficile, 18 victoires contre 20 au niveau moyen. Ces données ne montrent de différence dans aucun sens.
- Imaginer **plusieurs mondes est indispensable** : avec un seul monde et le même budget, l'IA passe de 18 à 2 victoires
  sur 30 au niveau moyen.
- Le **test d'écart** est ce qui rend l'IA compétitive : sans lui (PIMC pur), 1 victoire sur 30.
- Des simulations **heuristiques** valent mieux que des simulations aléatoires : 18 victoires contre 8 (`p` = 0,006).
- Au-delà, nombre de mondes, budget, C et γ ne montrent **aucun effet démontrable** avec 30 parties.

## 1. Protocole

- **Mêmes labyrinthes pour tous.** Au sein d'une expérience, chaque agent joue les graines 0 à 29.
- **Graines séparées.** Les réglages ont été choisis sur d'autres graines (à partir de 10 000). Les graines
  d'évaluation n'ont servi qu'une fois le code figé.
- **30 parties par agent et par niveau**, le minimum visé. Une partie MCTS de niveau moyen demande une à deux minutes
  de calcul ; aller à 100 aurait pris plusieurs heures de plus.
- **Budget fixe** (nombre de simulations, pas de limite de temps) : les parties sont reproductibles.
- **Intervalle de confiance** à 95 % de Wilson, adapté aux petits effectifs.
- **Comparaison appariée.** Deux agents ayant joué le même labyrinthe sont comparés par un test des signes : seules
  comptent les parties que l'un gagne et l'autre perd.
- **Temps de décision** mesurés avec 8 processus en parallèle sur un ordinateur portable (Intel i7-1255U). Ils se
  comparent entre eux, mais sont plus élevés que pour une partie seule.

Même graine signifie même labyrinthe et même suite de nombres aléatoires au départ. Deux agents qui agissent
différemment consomment ensuite cette suite différemment : pièges probabilistes et ennemis peuvent diverger.

## 2. Agents et réglages

| Agent | Description |
|---|---|
| Aléatoire | action uniforme parmi les actions possibles |
| Heuristique | explore, prend la clé, évite les dangers connus ; aucune simulation |
| MCTS, 1 monde | une seule déterminisation, 180 simulations |
| MCTS, plusieurs mondes | 30 déterminisations × 6 simulations (profil standard) |

Les deux agents MCTS ont le même budget total : 180 simulations par décision. Réglage commun : C = 0,5, γ = 1,
simulations heuristiques d'au plus 300 tours, moyenne des valeurs, seuil d'écart 2.

### Choix des réglages

Les valeurs initiales (15 × 100, C = 1,414, γ = 0,99, 10 % d'actions aléatoires dans les simulations) jouaient **moins
bien que l'heuristique seule**. Les essais sur les graines de réglage ont conduit à quatre changements :

| Constat | Correction |
|---|---|
| avec γ < 1, repousser une défaite probable est rentable : l'agent attend | γ = 1 |
| des simulations bruitées cachent les petites différences entre actions | ni bruit ni action aléatoire dans les simulations |
| les moyennes de directions voisines sont presque égales : l'agent fait des allers-retours | test d'écart apparié |
| une simulation annulait aussitôt une nouvelle direction, qui ne valait donc jamais rien | demi-tour immédiat interdit |

Derniers essais, niveau moyen, 24 graines de réglage : heuristique 14/24, 30 × 6 avec seuil 1 : 14/24, avec seuil 2 : 16/24,
avec simulations coupées à 60 tours : 16/24. Ces écarts sont trop petits pour départager les réglages : le choix final
(seuil 2, simulations longues) reste en partie arbitraire.

## 3. Comparaison des agents

| Niveau | Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Facile | Aléatoire | 0/30 | 0 % – 11 % | – | 94 ± 13 | < 1 | 0 / 30 | < 0,001 |
| Facile | Heuristique | 30/30 | 89 % – 100 % | 56 | 43 ± 12 | < 1 | référence | – |
| Facile | MCTS, 1 monde | 8/30 | 14 % – 44 % | 20 | 98 ± 14 | 317 | 0 / 22 | < 0,001 |
| Facile | MCTS, plusieurs mondes | 30/30 | 89 % – 100 % | 56 | 45 ± 15 | 404 | 0 / 0 | 1,000 |
| Moyen | Aléatoire | 0/30 | 0 % – 11 % | – | 122 ± 31 | < 1 | 0 / 20 | < 0,001 |
| Moyen | Heuristique | 20/30 | 49 % – 81 % | 34 | 107 ± 24 | < 1 | référence | – |
| Moyen | MCTS, 1 monde | 2/30 | 2 % – 21 % | 22 | 133 ± 27 | 715 | 0 / 18 | < 0,001 |
| Moyen | MCTS, plusieurs mondes | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | 2 / 4 | 0,688 |
| Difficile | Aléatoire | 0/30 | 0 % – 11 % | – | 183 ± 47 | < 1 | 0 / 8 | 0,008 |
| Difficile | Heuristique | 8/30 | 14 % – 44 % | 27 | 185 ± 22 | < 1 | référence | – |
| Difficile | MCTS, 1 monde | 0/30 | 0 % – 11 % | – | 195 ± 26 | 1171 | 0 / 8 | 0,008 |
| Difficile | MCTS, plusieurs mondes | 8/30 | 14 % – 44 % | 44 | 180 ± 33 | 2089 | 1 / 1 | 1,000 |

*Gagne / perd seul* : parties que l'agent gagne et que l'agent de référence (ici l'heuristique) perd, et l'inverse. `p` :
probabilité d'un partage au moins aussi déséquilibré si les deux agents se valaient. Énergie moyenne : victoires seulement.

![Taux de victoire par difficulté](resultats/victoires_par_difficulte.png)

L'agent aléatoire ne gagne jamais. L'heuristique est une référence solide, et l'IA à plusieurs mondes fait jeu égal avec
elle : au niveau moyen, elles n'obtiennent un résultat différent que sur 6 labyrinthes sur 30.

![Énergie restante](resultats/agents_energie.png)

L'IA semble finir ses victoires avec plus d'énergie au niveau moyen (48 contre 34). **Il ne faut pas en conclure qu'elle
est plus économe** : sur les 16 labyrinthes gagnés par les deux, elle fait mieux 8 fois et moins bien 7 fois.

![Temps de décision](resultats/agents_temps.png)

Pour ce résultat équivalent, elle réfléchit environ une seconde par décision, contre moins d'une milliseconde.

## 4. Nombre de déterminisations

Budget total constant de 180 simulations : 1 × 180, 5 × 36, 15 × 12, 30 × 6. Niveau moyen.

| Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 monde | 2/30 | 2 % – 21 % | 22 | 133 ± 27 | 715 | 0 / 16 | < 0,001 |
| 5 mondes | 18/30 | 42 % – 75 % | 31 | 110 ± 25 | 610 | 4 / 4 | 1,000 |
| 15 mondes | 22/30 | 56 % – 86 % | 37 | 103 ± 24 | 734 | 5 / 1 | 0,219 |
| 30 mondes | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | référence | – |

![Nombre de mondes](resultats/determinizations_victoires.png)

Avec un seul monde, l'IA joue comme si sa supposition était la vérité. Une réserve : le test d'écart compare des mondes
entre eux, donc il **ne peut pas s'appliquer à un monde unique**. L'effondrement mélange ces deux causes. De 5 à
30 mondes, les écarts ne sont pas significatifs.

## 5. Budget de simulation

30 mondes, niveau moyen.

| Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| 3 par monde | 21/30 | 52 % – 83 % | 35 | 108 ± 23 | 812 | 5 / 2 | 0,453 |
| 6 par monde | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | référence | – |
| 12 par monde | 20/30 | 49 % – 81 % | 29 | 112 ± 24 | 1891 | 3 / 1 | 0,625 |

![Budget](resultats/budget_victoires.png)
![Temps selon le budget](resultats/budget_temps.png)

Quadrupler les simulations double environ le temps sans gain visible. Dans cette plage, augmenter le budget ne
semble pas être le bon levier.

## 6. Politique de simulation

| Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| Aléatoire | 8/30 | 14 % – 44 % | 34 | 112 ± 27 | 678 | 1 / 11 | 0,006 |
| Heuristique | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | référence | – |
| Informée | 19/30 | 46 % – 78 % | 42 | 102 ± 25 | 689 | 5 / 4 | 1,000 |

![Politiques de simulation](resultats/rollouts_victoires.png)

Un joueur aléatoire n'atteint presque jamais la sortie : ses simulations se terminent presque toutes mal et ne distinguent pas les
actions. La politique informée, qui connaît le monde supposé, ne fait pas mieux que l'heuristique.

## 7. Constante d'exploration

| Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| C = 0,1 | 19/30 | 46 % – 78 % | 45 | 104 ± 25 | 1117 | 1 / 0 | 1,000 |
| C = 0,5 | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | référence | – |
| C = 1,414 | 20/30 | 49 % – 81 % | 44 | 104 ± 23 | 1143 | 3 / 1 | 0,625 |

![Constante d'exploration](resultats/exploration_victoires.png)

Aucun effet mesurable, ce qui est logique avec 6 simulations par monde : l'essentiel sert à essayer chaque action une fois.

## 8. Effet des choix de conception

| Agent | Victoires | IC 95 % | Énergie (victoires) | Tours | Décision moy. (ms) | Gagne / perd seul | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| Réglage retenu | 18/30 | 42 % – 75 % | 48 | 105 ± 26 | 1044 | référence | – |
| Sans seuil (PIMC pur) | 1/30 | 1 % – 17 % | 19 | 132 ± 23 | 1166 | 0 / 17 | < 0,001 |
| Actualisation 0,99 | 22/30 | 56 % – 86 % | 42 | 104 ± 31 | 1252 | 5 / 1 | 0,219 |
| Mondes retirés à chaque tour | 20/30 | 49 % – 81 % | 43 | 103 ± 23 | 1680 | 4 / 2 | 0,688 |

![Choix de conception](resultats/decision_victoires.png)

- **Le test d'écart est décisif.** Sans lui, l'agent hésite entre des directions presque équivalentes et s'épuise.
- **γ = 1 n'est pas confirmé.** La raison théorique demeure, mais γ = 0,99 obtient ici 22 victoires contre 18, sans que
  l'écart soit significatif. Le test d'écart limite sans doute l'attente que γ < 1 encourageait sans lui.
- **Garder les mondes** d'un tour à l'autre ne change pas les victoires de façon mesurable, mais réduit le temps de
  décision d'environ un tiers.

Certaines variantes dépassent le réglage retenu (15 mondes, γ = 0,99). Nous ne l'avons **pas modifié après coup** :
choisir le meilleur score sur les graines d'évaluation donnerait un résultat trop optimiste.

## 9. Pourquoi l'IA ne dépasse-t-elle pas l'heuristique ?

Elle s'en écarte rarement. Sur 8 parties de réglage au niveau moyen (798 décisions) :

| Décision | Part |
|---|---:|
| la recherche préfère la même action que l'heuristique | 38 % |
| elle en préfère une autre, mais l'écart n'est pas significatif : action heuristique jouée | 58 % |
| elle s'écarte réellement de l'heuristique | 4 % |

L'agent final est donc surtout une heuristique que MCTS corrige de temps en temps, et ces corrections ne rapportent pas
de victoires mesurables.

Trois explications plausibles, non départagées par ces expériences :

1. les simulations prolongent chaque action par l'heuristique : la recherche ne voit que ce que celle-ci sait exploiter ;
2. *strategy fusion* : dans chaque monde, l'arbre profite d'informations que le joueur n'aura pas ;
3. le bon choix diffère rarement de celui de l'heuristique, et l'écart se noie dans la variation entre mondes.

## 10. Limites

- 30 parties par cas : un écart réel de 10 à 15 points resterait le plus souvent invisible.
- Les comparaisons des sections 4 à 8 portent sur le seul niveau moyen.
- 21 comparaisons ont été faites : une ou deux peuvent paraître notables par hasard. Les effets à `p` < 0,001 (monde
  unique, absence de seuil) restent solides. Celui des simulations aléatoires (`p` = 0,006) est net, mais moins sûr.
- Les temps dépendent de la machine, qui servait aussi à d'autres tâches pendant l'évaluation.

## 11. Améliorations possibles

- *Information Set MCTS*, pour réduire la strategy fusion.
- Pondérer les mondes selon leur vraisemblance au lieu de leur donner le même poids.
- Une politique de simulation plus variée, qui sache poursuivre d'autres plans que l'heuristique.
- Accélérer les simulations, puis refaire les comparaisons sur 100 à 300 parties.

## 12. Reproduire

```powershell
$env:PYTHONPATH = "src"
```

```powershell
.venv\Scripts\python -m escape_mind.experiments.comparison agents determinizations budget exploration rollouts decision --games 30 --workers 8 --reuse --output results/ia
```

```powershell
.venv\Scripts\python -m escape_mind.experiments.plots --input results/ia
```

Compter environ 2 h 20. Les victoires et les tours seront identiques, pas les temps.
