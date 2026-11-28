# Proposition indépendante (Fable) : réduire le coût du modèle de vision

Date : 2026-11-28.
Écrit à partir du seul prompt de cadrage : aucun fichier de `experiments/cv_filter/` ni document d'analyse du dépôt n'a été lu, aucun code écrit, aucun appel payant.
Tous les chiffres ci-dessous sont des ordres de grandeur calculés à la main.
Les prix de modèles cités sont des hypothèses de mémoire, à vérifier sur la grille tarifaire actuelle.

## 1. Le problème, reformulé

### L'arithmétique de départ

Une caméra produit 360 fenêtres de 10 s par heure.
À 0,024 $ la fenêtre, tout envoyer coûte 8,64 $/h, soit 5,4 fois l'opérateur (1,6 $/h).
Le seuil de rentabilité est de 67 fenêtres par heure, soit 18,5 % des fenêtres.

| Caméra | Fenêtres avec activité | Coût avec un filtre parfait | Rapport à l'opérateur |
|---|---|---|---|
| Calme | 10 à 13 % | 0,86 à 1,12 $/h | 0,5 à 0,7 |
| Chargée | 76 à 91 % | 6,6 à 7,9 $/h | 4,1 à 4,9 |

Un filtre parfait sur « il se passe quelque chose » suffit donc à peine sur les caméras calmes et ne peut pas suffire sur les caméras chargées.
Sur une caméra chargée, aucun filtre de présence ou d'activité ne passe sous l'opérateur, quelle que soit sa qualité.
Il faut soit diviser le prix d'un regard par 5 au minimum (par 15 pour être à l'aise), soit cesser de déclencher sur l'activité.

### Ce que je crois être le vrai problème

Le système déclenche sur « quelqu'un fait quelque chose », alors que la cible est « quelque chose d'anormal se passe ».
Dans un gymnase, la première condition est vraie 76 à 91 % du temps, la seconde probablement bien moins de 1 % du temps.
Le problème est une allocation d'attention sous budget : où regarder cher, avec quel niveau de détail, pour quel type d'événement.

### En quoi l'objectif est mal posé

1. **La comparaison à l'opérateur n'est pas à rappel égal.**
   1,6 $/h par caméra suppose un opérateur partagé entre de nombreux écrans, donc un opérateur qui rate beaucoup.
   De plus le système aide l'opérateur sans le remplacer : son coût s'ajoute.
   La bonne cible est un coût par heure-caméra à rappel et latence fixés, pas un seuil symbolique à 1,6 $.

2. **« Ne rien rater » n'est pas mesurable sur MEVA.**
   Les 37 activités de MEVA sont surtout banales (ouvrir une porte, parler, porter un objet).
   À ma connaissance, MEVA contient l'abandon d'objet et le vol, mais ni chute ni bagarre.
   Le rappel sur « activité annotée MEVA » est donc un indicateur indirect, pas le rappel de sécurité.
   Les acteurs de MEVA jouent des scénarios : la densité d'activité est sans doute plus élevée que sur un vrai site calme.

3. **Les événements cibles ne sont pas de même nature.**
   Une chute ou une bagarre est brève et cinétique.
   Un objet abandonné ou un rôdeur est un état qui dure des minutes : une fenêtre de 10 s ne peut pas le voir, par construction.
   Une intrusion est une règle de zone et d'horaire.
   Un mécanisme unique (fenêtre de 10 s envoyée au modèle) est mal adapté à au moins trois des cinq exemples cités.

4. **« Alerte rapide » n'est pas chiffrée.**
   Je propose un budget par type : moins de 30 s pour chute et bagarre, moins de 10 s pour une intrusion, quelques minutes pour l'objet abandonné et le rôdeur (leur définition contient déjà une durée).

5. **Le coût des fausses alertes est absent.**
   Si un opérateur à 25 $/h (mon hypothèse) passe 20 s sur une fausse alerte, elle coûte 0,14 $, soit environ 6 appels au modèle.
   Un système bon marché en appels mais bavard coûte plus cher qu'il n'y paraît.
   Il faut suivre les fausses alertes par heure-opérateur au même titre que le coût d'appel.

6. **Le prix de 0,024 $ est traité comme une constante.**
   C'est le plus gros levier.
   De mémoire, une image basse résolution coûte quelques centaines de jetons, et 10 s de vidéo à 1 image/s quelques milliers.
   0,024 $ suggère un modèle haut de gamme, beaucoup d'images, ou beaucoup de jetons de sortie et de réflexion.
   Décomposer ce chiffre (entrée, sortie, réflexion) est la première chose à faire, et c'est gratuit.

7. **Une limite physique que rien ne contourne.**
   Une personne de 34 à 52 px de haut contient peu d'information.
   Si l'image entière est réduite avant d'entrer dans le modèle, cette personne tombe à 12 à 25 px : on paie cher un regard presque aveugle.
   Il faut définir par caméra une zone utile où la détection est promise, et le dire pour le reste.

### Critère que je propose

Pour chaque type d'événement : rappel et délai d'alerte.
Pour chaque caméra : coût par heure et fausses alertes par heure.
Le tout comparé à budget fixé, sous forme de courbes rappel en fonction du coût, et non d'un point unique.

## 2. Trois approches

### Approche A : payer moins cher chaque regard (cascade, découpes d'acteurs)

**Principe.**
On change ce qu'on envoie et à quel modèle.
Un détecteur de personnes local et gratuit repère les acteurs.
Pour chaque fenêtre, on compose une planche-contact : 3 ou 4 instants (début, milieu, fin), découpés autour des acteurs à la résolution native, assemblés en une seule image.
Cette planche part vers un modèle bon marché (classe Flash-Lite), réflexion désactivée, sortie structurée de quelques jetons : « rien », « doute », « alerte » et le type.
Seuls « doute » et « alerte » déclenchent l'appel complet à 0,024 $ sur la vidéo.
Le filtre de mouvement reste en amont sur les caméras calmes.

**Coût attendu.**
Hypothèse : un regard bon marché coûte 0,0003 à 0,001 $ (environ 1 000 jetons d'entrée, 20 à 50 de sortie).

| Caméra | Regards bon marché | Escalades | Total |
|---|---|---|---|
| Chargée | 360/h, soit 0,11 à 0,36 $/h | 2 à 10 % des fenêtres, soit 0,17 à 0,86 $/h | 0,3 à 1,2 $/h |
| Calme | 55 à 90/h après filtre, soit 0,02 à 0,09 $/h | 1 %, soit 0,09 $/h | 0,1 à 0,2 $/h |

Le coût ne dépend presque plus de l'affluence.
Il dépend du taux d'escalade, qui doit rester sous 15 % environ pour passer sous l'opérateur.

**Risque de rater.**
Le rappel est borné par le modèle bon marché, sur 3 ou 4 images fixes.
Un geste de moins d'une seconde entre deux images est invisible, mais une chute laisse un état durable (personne au sol) et une bagarre dure en général plusieurs secondes.
Le détecteur local peut rater les personnes lointaines ; il faut alors envoyer aussi une vue d'ensemble réduite.
Le modèle reste ouvert : il peut signaler un événement non prévu, ce que les approches B et C font mal.

**Latence.**
10 s de fenêtre, 1 à 3 s de regard bon marché, 3 à 10 s d'escalade : 15 à 25 s.
Des fenêtres glissantes toutes les 5 s doublent le coût du premier étage et gagnent 5 s.

**Gratuit hors ligne.**
- Décomposer les 0,024 $ à partir des journaux existants.
- Calculer le nombre de jetons d'une planche avec les règles documentées de tarification des images.
- Avec les boîtes MEVA : nombre d'acteurs simultanés, surface des découpes, taille des planches par caméra.
- Rappel du détecteur local sur les acteurs annotés, selon leur hauteur en pixels.
- Analyse de sensibilité : quel rappel et quel taux de faux « doute » le premier étage doit atteindre pour un coût cible.

**Payant.**
Le rappel et le taux d'escalade réels du modèle bon marché sur les planches.
Un essai de 500 planches et 100 escalades coûte environ 3 $.

### Approche B : détecteurs locaux par type, le modèle devient vérificateur et professeur

**Principe.**
On change le rôle du modèle.
Chaque type d'événement reçoit un détecteur local adapté, qui tourne sur toutes les images :
- intrusion : personne détectée dans une zone interdite à un horaire donné ;
- objet abandonné : objet immobile dont le porteur s'est éloigné depuis N secondes ;
- rôdeur : durée de présence d'une trajectoire dans une zone ;
- chute : pose ou rapport hauteur/largeur de la boîte, avec persistance au sol ;
- bagarre : énergie de mouvement et proximité entre deux trajectoires.

Le modèle payant n'intervient que dans deux cas.
Il vérifie les candidats avant ou juste après l'alerte à l'opérateur, pour réduire les fausses alertes.
Il audite un échantillon aléatoire de 1 % des fenêtres, pour estimer ce que les détecteurs ratent et régler les seuils par caméra.

**Coût attendu.**
Calcul local : 0,02 à 0,05 $/h par caméra sur un GPU partagé (hypothèse).
Caméra chargée : 5 à 20 candidats par heure, soit 0,12 à 0,48 $/h, plus 0,09 $/h d'audit, donc 0,25 à 0,6 $/h.
Caméra calme : moins de 0,15 $/h.
Le coût suit le nombre de candidats, pas l'affluence.

**Risque de rater.**
C'est le plus élevé des trois pour les événements imprévus : ce qui n'a pas de détecteur n'est jamais vu, sauf par l'audit.
La pose à 34 à 52 px est peu fiable.
Dans un gymnase, le sport ressemble à une bagarre et les exercices au sol à une chute : soit beaucoup de candidats, soit des seuils qui ratent.
En revanche c'est la meilleure approche pour l'objet abandonné, le rôdeur et l'intrusion, qui sont des états et des règles.

**Latence.**
La meilleure : 1 à 3 s pour le déclenchement local.
On peut pré-alerter l'opérateur tout de suite, puis confirmer ou annuler après vérification.

**Gratuit hors ligne.**
Presque tout : rappel et taux de candidats de chaque détecteur sur MEVA (abandon d'objet, entrées et sorties) et sur des jeux publics de chutes et de bagarres utilisés en local.
Les marcheurs ordinaires ne sont pas annotés dans MEVA : le taux de faux candidats doit être mesuré en faisant tourner les détecteurs sur la vidéo, pas déduit des annotations.

**Payant.**
La précision du modèle comme vérificateur, et le coût réel de l'audit.

### Approche C : budget fixe et anomalie par rapport à la normale de la caméra

**Principe.**
On change le moment de l'appel.
Chaque caméra reçoit un budget d'appels par heure, par exemple 20 à 40.
Un modèle local apprend la normale de cette caméra, par zone et par heure : niveaux de mouvement, vitesses, postures, densité.
Chaque fenêtre reçoit un score d'écart à cette normale.
Un seau à jetons dépense le budget en ligne sur les fenêtres les plus anormales.
En complément, une image réduite par minute part vers un modèle bon marché pour suivre les états lents.

**Coût attendu.**
Fixé d'avance : 20 à 40 appels/h font 0,48 à 0,96 $/h, plus environ 0,05 $/h de ronde, sur toute caméra.
Sur les caméras calmes, le budget n'est pas consommé : 0,1 à 0,3 $/h.

**Risque de rater.**
Explicite et réglable, mais réel : sur une caméra chargée on ne regarde que 6 à 11 % des fenêtres.
Tout repose sur le classement.
Un événement grave qui ressemble à la normale (un vol discret, une bagarre dans un cours de sport) est raté.
Une période entièrement anormale (une sortie de classe) épuise le budget.

**Latence.**
Décision en ligne dès la fin de la fenêtre : 12 à 20 s.

**Gratuit hors ligne.**
Tout le classement : courbes de rappel en fonction du budget sur MEVA, par caméra.
Limite : MEVA n'a pas de vraies anomalies, donc on mesure le classement de l'activité annotée, pas celui du danger.

**Payant.**
Rien pour le classement ; seulement la ronde bon marché et la qualité des réponses sur les fenêtres retenues.

## 3. Comparaison

| | A : regard bon marché | B : détecteurs + vérificateur | C : budget + anomalie |
|---|---|---|---|
| Coût, caméra chargée | 0,3 à 1,2 $/h | 0,25 à 0,6 $/h | 0,5 à 1,0 $/h, fixé |
| Coût, caméra calme | 0,1 à 0,2 $/h | moins de 0,15 $/h | 0,1 à 0,3 $/h |
| Événements imprévus | vus | non vus, sauf audit | vus s'ils sont atypiques |
| Événements lents | mal vus | bien vus | vus par la ronde |
| Latence | 15 à 25 s | 1 à 3 s en pré-alerte | 12 à 20 s |
| Validable gratuitement | en partie | presque tout | le classement seulement |

## 4. Mon choix

**Je choisis A comme cœur, avec les règles d'état de B pour les événements lents.**

1. A attaque le terme dominant.
   Le filtrage est borné par l'affluence (76 à 91 %), le prix du regard ne l'est pas.
   Diviser ce prix par 20 à 50 règle le cas des caméras chargées sans exiger un filtre qui n'existe pas.

2. A garde un modèle généraliste sur toutes les fenêtres actives.
   B et C bornent le rappel par des détecteurs écrits à la main ou par une notion de normale, précisément là où un gymnase les met en défaut.

3. A traite en même temps le coût et la petite taille des personnes, grâce aux découpes à résolution native.

4. L'objet abandonné, le rôdeur et l'intrusion ne relèvent pas d'une fenêtre de 10 s.
   Les règles locales de B les couvrent pour un coût quasi nul et une latence meilleure.
   Je les ajoute telles quelles, sans les détecteurs de chute et de bagarre de B, trop fragiles.

5. Je garde de C une seule idée : un plafond d'appels par heure comme garde-fou de coût.

**Faiblesse assumée.**
A est l'approche dont le résultat clé (rappel et taux d'escalade du modèle bon marché) ne se mesure pas gratuitement.
L'essai coûte toutefois environ 3 $ et tranche la question.

**Ce qui me ferait changer d'avis.**
- Si la décomposition des 0,024 $ montre qu'ils viennent surtout de la sortie ou de la réflexion, il suffit de corriger l'appel actuel, sans cascade.
- Si le modèle bon marché escalade plus de 15 % des fenêtres chargées, ou rate nettement plus que le modèle complet sur les mêmes fenêtres, je me replie sur B avec audit.

**Ordre des essais.**
1. Gratuit : décomposer les 0,024 $.
2. Gratuit : taille et nombre de jetons des planches à partir des boîtes MEVA, rappel du détecteur local selon la taille des personnes.
3. Gratuit : analyse de sensibilité du coût total au rappel et au taux d'escalade du premier étage.
4. Payant, environ 3 $ : 500 planches et 100 escalades, réparties entre caméras calmes et chargées.
