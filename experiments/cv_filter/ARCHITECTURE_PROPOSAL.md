# Proposition d'architecture : comparaison, hybride et plan d'évaluation

Date : 2026-11-28.
Lu pour ce document : `MEVA_CEILING.md`, `meva_ceiling_plan.json`, `meva_ceiling.py`, et ma proposition `FABLE_INDEPENDENT.md` (commit `261f342`).
Rien n'a été lancé, aucun code écrit, aucun appel payant.

**Étiquettes.**
[M] mesuré par vous. [S] simulé par vous au prix de 0,0246 $ par fenêtre. [F] mon estimation à la main, non mesurée. [F?] estimation que je juge optimiste.

## Résumé

1. Nous arrivons à la même conclusion par deux chemins : sur caméra chargée, aucun déclencheur ne suffit, il faut baisser le prix du regard ou passer en vérification d'alerte.
2. Votre travail est mesuré et le mien ne l'est pas. Il corrige deux points de ma proposition, et je change d'avis sur l'un d'eux (les découpes pilotées par un détecteur).
3. Je pense que le plafond O4/O5 est optimiste aussi sur le rappel, pas seulement sur le coût, et que le critère « une fenêtre envoyée chevauche l'événement » flattera le filtre combiné.
4. L'hybride proposé : votre filtre V3 décide **s'il faut regarder et où**, votre filtre combiné décide **quel type de regard**, un petit modèle regarde toutes les fenêtres actives, et le modèle actuel n'est appelé que sur doute ou sur candidat de règle.
5. Un seul test payant est nécessaire, à environ 15 $ [F]. S'il échoue, l'architecture se replie sur votre plan actuel sans rien jeter.

## 1. Comparaison

| Critère | V3 actuel | Filtre combiné (votre prochaine idée) | Détecteur + suivi (O4/O5) | Ma proposition (regard bon marché + escalade) |
|---|---|---|---|---|
| Coût, caméra calme | 1,82 à 2,44 $/h [S] | environ 1,4 $/h [F] | plafond 0,59 à 0,89 $/h [S], réel plutôt 1 à 2 $/h [F] | 0,1 à 0,2 $/h [F?], révisé à 0,2 à 0,45 $/h [F] |
| Coût, caméra chargée | 7,75 à 8,49 $/h [S] | 3 à 7 $/h [F] | plafond 3,84 à 6,85 $/h [S] | 0,3 à 1,2 $/h [F?], révisé à 0,65 à 1,45 $/h [F] |
| Événements ratés | 38 sur 2 019, 0 sur caméras calmes [M] | inconnu ; les événements courts entre deux envois d'une scène qui continue | 1 sur 2 019 au plafond [S], optimiste (voir 2.3) | ceux de V3, plus ceux que le petit modèle classe « rien » : inconnu |
| Latence d'alerte | fin de fenêtre + appel : 13 à 20 s | idem pour une nouveauté ; jusqu'à 40 s de plus dans une scène qui continue | idem à l'apparition ; rien ensuite sauf immobilité de 30 s | 15 à 25 s [F] |
| Complexité | existe | faible : une machine à états sur les signaux V3 | forte : GPU, réglage du suivi, changements d'identité | moyenne : composition de planches, second modèle, escalade |
| Petites personnes (34 à 52 px) | bon : 14 ratés « trop petits », tous sur G339 [M] | hérite de V3 | faible : objets « petits » pour un détecteur, non mesuré | dépendait d'un détecteur (faible) ; révisé pour hériter de V3 |
| Fiabilité de l'évaluation hors ligne | forte pour le filtrage : plan figé, bootstrap, audit, scoreur NIST | simulable entièrement, mais flattée par le critère de chevauchement | l'oracle ne suffit pas ; il faut faire tourner un vrai détecteur | faible : le chiffre clé exige un appel payant |

**Chiffres optimistes, les miens d'abord.**
- **0,0003 à 0,001 $ par regard bon marché.** Jamais mesuré. Avec des tuiles à résolution native, une planche pèse plutôt 3 000 à 5 000 jetons : je retiens 0,0005 à 0,0015 $ [F].
- **Taux d'escalade de 2 à 10 %.** Inventé. Dans un gymnase, un petit modèle peut classer le sport en « doute » très souvent.
- **Filtre amont à 15 à 25 % sur caméra calme.** Vous mesurez 27,5 % [M], et 37 fenêtres « vides » sur 40 montrent un mouvement réel [M]. Mon chiffre était trop bas.
- **Rappel du petit modèle.** Supposé proche du modèle complet, sans aucune preuve.

**Chiffres optimistes, les vôtres.**
- **Plafond O4/O5** : vous le signalez pour le coût. Je pense qu'il l'est aussi pour le rappel (2.3).
- **« 38 ratés sur 2 019 »** : c'est le rappel de l'envoi, pas de l'alerte. Le modèle peut ne rien voir dans une fenêtre envoyée, surtout avec des personnes de 34 à 52 px.
- **Filtre combiné à 30 s** : sur une scène qui ne s'arrête jamais, le plancher est d'une fenêtre sur trois, soit 2,95 $/h, au-dessus de l'opérateur.

## 2. Où chacun a raison

### 2.1 Où votre approche est meilleure

- **Elle est mesurée.** Plan figé avant calcul, intervalles par caméra, audit à l'œil, contrôle par le scoreur NIST. Ma proposition est un calcul de coin de table.
- **V3 règle déjà le problème d'échelle sans détecteur.** 520 des 564 ratés de C2 étaient une question de taille [M], et V3 en laisse 38. Je proposais un détecteur de personnes pour localiser les acteurs : c'est moins robuste et plus cher que votre grille 4×4.
- **Le rappel de filtrage sur caméra calme est acquis** (100 % sur le test [M]). Je n'avais aucune garantie équivalente.
- **L'audit des fenêtres « vides » change la lecture du coût calme** : l'écart entre V3 et le plafond vient des annotations incomplètes, pas d'erreurs du filtre. Je n'aurais pas pu le deviner.
- **Le filtre combiné est gratuit à évaluer et simple à construire.** Mon approche demande un second modèle et un test payant.

### 2.2 Où la mienne est meilleure

- **C'est la seule qui passe sous l'opérateur sur caméra chargée**, si le test payant confirme. Votre analyse conclut elle-même que ce cas dépend du prix par fenêtre ; ma proposition dit comment le baisser.
- **Elle n'échantillonne pas dans le temps.** Chaque fenêtre active reçoit un regard. Le filtre combiné ne voit qu'une fenêtre sur trois dans une scène qui continue.
- **Elle traite la visibilité des petites personnes par le modèle**, pas seulement par le filtre. Une personne de 34 px dans une image entière réduite est probablement illisible pour le modèle ; une tuile à résolution native lui donne tous les pixels disponibles.
- **Elle sépare les événements lents** (objet abandonné, rôdeur, intrusion), qui relèvent de règles d'état et non d'une fenêtre de 10 s.

### 2.3 Ce que vous avez peut-être mal vu

1. **O4 est un oracle de début d'activité, pas d'apparition d'une personne.**
   Vous mesurez qu'aucune boîte n'existe hors des activités de l'acteur.
   La première boîte d'une piste est donc, par construction, le début de sa première activité annotée.
   Un vrai suivi voit la personne entrer dans le champ, parfois plusieurs minutes avant l'activité, puis n'envoie plus rien si elle bouge.
   Le « 1 raté sur 2 019 » ne se transfère donc pas à un vrai déclencheur d'apparition.
   C'est une déduction à partir du code et de votre mesure, à vérifier (étape 0 du plan).

2. **Le critère de rappel ignore le délai et la durée.**
   Un événement est compté dès qu'une fenêtre envoyée le chevauche, même la dernière d'une activité de cinq minutes.
   Ce critère convient à V3, qui envoie presque tout ce qui bouge.
   Il flattera tout filtre à échantillonnage (envoi toutes les 30 s, immobilité), car les longues activités croiseront toujours un envoi.

3. **Les 2 019 événements sont dominés par les caméras chargées et par des activités banales.**
   Les caméras calmes ne portent que 101 références [M].
   Le « 100 % » calme repose donc sur peu d'événements, et le rappel global pèse surtout le gymnase.
   Vous suivez déjà à part les événements d'objet et les entrées et sorties : ce sont eux qu'il faut mettre en tête.

4. **Une personne tombée qui ne bouge plus ne produit aucun mouvement.**
   La chute elle-même déclenche V3, mais les fenêtres suivantes sont silencieuses.
   Le signal de changement persistant (`still_change`) est le bon filet ; il mérite d'être évalué comme une règle à part entière.

5. **Jour seulement, 11 caméras, 20 minutes chacune.**
   Vous le dites. J'ajoute que la nuit est le cas d'usage principal de l'intrusion.

### 2.4 Ce sur quoi je change d'avis

- **Les découpes ne doivent pas dépendre d'un détecteur.**
  Je proposais de découper autour des personnes détectées.
  Avec des acteurs médians de 34 à 52 px sur G339 et G424 [M], le détecteur serait le maillon faible du rappel.
  Je découpe désormais selon les cellules actives de V3, dont le rappel est mesuré.
- **Le détecteur avec suivi sort du chemin critique.**
  Je le garde comme mesure gratuite (étape 4), et éventuellement comme enrichissement des règles sur caméra calme.
- **Mes coûts calmes étaient trop bas.**
  Je les révise à 0,2 à 0,45 $/h, avec 27,5 % de fenêtres actives.
- **Je ne change pas d'avis sur le fond** : le levier principal est le prix du regard, et votre analyse le confirme.
- **Votre filtre combiné a sa place, mais dans un autre rôle** : il ne décide plus si on envoie, il décide de la priorité et du type de regard.

## 3. Architecture finale (hybride)

### 3.1 Principe

- **Local, gratuit, sur toutes les images :** le filtre V3 par cellule, la machine à états du filtre combiné, et des règles d'état pour les événements lents.
- **Payant, bon marché, sur chaque fenêtre active :** un petit modèle regarde une planche de tuiles à résolution native.
- **Payant, plein tarif, rarement :** le modèle actuel vérifie les doutes et les candidats de règle, sous un plafond horaire.
- **Hors ligne :** un audit aléatoire de 1 % des fenêtres mesure ce que la chaîne rate.

### 3.2 Flux de données

```mermaid
flowchart TD
    CAM["Caméra 1080p"] --> DEC["Décodage local<br/>flux d'analyse 384 px<br/>tampon 60 s en 1080p"]
    DEC --> LIVE{"D0 : flux vivant ?"}
    LIVE -- "non" --> TECH["Alerte technique"]
    LIVE -- "oui" --> V3["Filtre V3<br/>mouvement par cellule 4x4"]
    V3 --> D1{"D1 : fenêtre active ?"}
    D1 -- "non" --> DROP["Rien n'est envoyé"]
    D1 -- "oui" --> ETAT["Machine à états par cellule<br/>NOUVEAU, CONTINU, CHANGEMENT PERSISTANT"]
    DEC --> REGLES["Règles locales<br/>zone et horaire, changement persistant,<br/>présence prolongée"]
    ETAT --> REGLES
    ETAT --> PLANCHE["Composition de la planche<br/>tuiles des cellules actives, 3 instants<br/>+ vue d'ensemble réduite"]
    PLANCHE --> PETIT["Petit modèle (payant, bon marché)<br/>rien / doute / alerte + type"]
    PETIT --> D3{"D3 : doute ou alerte ?"}
    D3 -- "rien" --> FIN["Fin, résultat journalisé"]
    D3 -- "oui" --> D4{"D4 : budget horaire disponible ?"}
    REGLES -- "candidat" --> D4
    REGLES -- "intrusion" --> PRE["Pré-alerte immédiate<br/>marquée non vérifiée"]
    D4 -- "oui" --> PLEIN["Modèle complet (plein tarif)<br/>vidéo de la fenêtre et de la précédente"]
    D4 -- "non" --> NV["Alerte marquée non vérifiée"]
    PLEIN --> D5{"D5 : confirmé ?"}
    D5 -- "oui" --> ALERTE["Alerte opérateur<br/>type, cellule, extrait vidéo"]
    D5 -- "non" --> ANNULE["Pré-alerte annulée, journalisée"]
    PRE --> ALERTE
    NV --> ALERTE
    DROP -. "1 % au hasard" .-> AUDIT["Audit hors ligne<br/>modèle complet en différé"]
    FIN -. "1 % au hasard" .-> AUDIT
    AUDIT --> SUIVI["Suivi : ratés du filtre et du petit modèle,<br/>réglage des seuils par caméra"]
```

### 3.3 Local ou payant

| Composant | Où | Ce qui sort de la machine |
|---|---|---|
| Décodage, tampon 1080p, filtre V3, machine à états, règles | local | rien |
| Composition de la planche | local | rien |
| Petit modèle | payant | une image composée : tuiles des cellules actives à 3 instants (premier, pic de mouvement, dernier) et une vue d'ensemble réduite |
| Modèle complet | payant | la vidéo de la fenêtre et de la précédente, comme aujourd'hui |
| Audit | payant, en différé | 1 % des fenêtres, y compris celles que V3 a écartées |

### 3.4 Décisions et règles

Les valeurs sont des points de départ, à figer sur les caméras de développement avant tout test.

| Décision | Lieu | Règle |
|---|---|---|
| D0, flux vivant | local | Horodatages qui avancent et différence entre images non nulle. Une image figée ressemble à une scène vide : sans ce contrôle, une panne est silencieuse. |
| D1, fenêtre active | local, V3 | Paramètres V3 figés (4×4, 384 px, 0,004). Fenêtre inactive : rien n'est envoyé. |
| D2, état de la cellule | local | NOUVEAU : activité après 30 s de calme dans la cellule, ou changement fort. CONTINU : activité ininterrompue. CHANGEMENT PERSISTANT : écart au fond stable depuis 30 s sans mouvement. |
| D2b, forme de la planche | local | Jusqu'à 6 cellules actives : tuiles natives de ces cellules. Au-delà : image entière tuilée aux 3 instants. |
| D2c, candidats de règle | local | Intrusion : activité dans une zone interdite à l'horaire défini. Objet ou personne immobile : CHANGEMENT PERSISTANT de 30 s, renvoyé toutes les 60 s tant qu'il dure. Rôdeur : activité dans la même zone pendant plus de 5 minutes. |
| D3, escalade | sortie du petit modèle | « doute » ou « alerte » déclenche le modèle complet. « rien » clôt la fenêtre. |
| D4, budget | local | 40 appels plein tarif par heure et par caméra. Priorité : intrusion, puis « alerte », puis autres candidats de règle, puis « doute ». Budget épuisé : l'alerte part quand même, marquée non vérifiée. Aucun candidat n'est jeté en silence. |
| D5, alerte | sortie du modèle complet | Confirmation : alerte avec type, cellule et extrait. Infirmation : pré-alerte annulée et journalisée. |
| D6, audit | local, tirage aléatoire | 1 % de toutes les fenêtres, envoyées en différé au modèle complet. |

### 3.5 Coût attendu [F]

| Poste | Caméra calme | Caméra chargée |
|---|---|---|
| Petit modèle, 0,0005 à 0,0015 $ par regard | 99 regards/h : 0,05 à 0,15 $/h | 345 regards/h : 0,17 à 0,52 $/h |
| Modèle complet | 3 à 10 appels/h : 0,07 à 0,25 $/h | 18 à 36 appels/h : 0,44 à 0,89 $/h |
| Audit, 3,6 fenêtres/h | 0,04 à 0,09 $/h | 0,04 à 0,09 $/h |
| **Total** | **0,2 à 0,45 $/h** | **0,65 à 1,45 $/h**, plafonné à 1,6 $/h par D4 |

Sur caméra chargée, la marge sous l'opérateur est mince.
Elle tient si le taux d'escalade reste sous 10 %, ce que seul le test payant peut dire.

### 3.6 Modes de défaillance

| Défaillance | Ce qui se passe | Parade |
|---|---|---|
| Un détecteur perd une personne | Sans effet : aucun détecteur n'est sur le chemin du rappel. | Si un détecteur est ajouté plus tard pour les règles, la règle de mouvement par cellule reste active en parallèle. |
| Personne trop petite pour V3 (cas G339 : 14 ratés [M]) | La fenêtre n'est pas envoyée. | Déclarer la zone lointaine hors couverture pour cette caméra, ou y faire une ronde : une tuile native toutes les 60 s vers le petit modèle. |
| Scène très chargée (toutes les cellules actives) | L'état NOUVEAU ne veut plus rien dire. Chaque fenêtre reçoit un regard bon marché sur l'image entière tuilée. | Le coût du petit modèle est borné (0,5 $/h). Si le taux d'escalade dépasse 15 % sur une heure, la caméra passe en « règles seules » et est signalée non couverte pour chute et bagarre. |
| Personne dans la foule, partiellement cachée (3 cas sur 10 vus à l'œil [M]) | La fenêtre est envoyée, mais le modèle peut ne rien voir. | Aucune parade en temps réel. L'audit mesure le taux. |
| Acteur immobile (personne à terre, personne qui écrit un message) | Aucun mouvement, V3 se tait. | CHANGEMENT PERSISTANT crée un candidat après 30 s, puis toutes les 60 s. |
| Nuit, infrarouge, bruit du capteur | Soit le taux d'envoi explose, soit le contraste manque et le filtre rate. Non testé : MEVA est de jour. | Calibrer le seuil par régime de lumière. Surveiller le taux d'envoi : au-delà du double de la référence pendant 10 minutes, la caméra est signalée dégradée et le budget D4 protège le coût. |
| Saut d'exposition, pluie, caméra qui bouge | Plus de 12 cellules sur 16 changent d'un coup. | Traiter comme un événement global : un seul regard bon marché, recalibrage, pas d'escalade automatique. |
| Flux figé ou perdu | Ressemble à une scène vide. | D0 : alerte technique. |
| Modèle payant lent ou en panne | Les regards s'accumulent. | Délai de 5 s : au-delà, les candidats de règle et les cellules NOUVEAU partent à l'opérateur, marqués non vérifiés. Le reste est journalisé pour l'audit. |
| Le petit modèle répond « rien » à tort | Raté silencieux. | Aucune parade en temps réel. C'est le risque principal de l'architecture, et la raison du test payant et de l'audit permanent. |

## 4. Plan d'évaluation

Comme pour le plafond, je propose de figer ce plan dans un fichier avant tout calcul.

### 4.1 Gratuit, sur MEVA

**Préalable.** Faire remplir la feuille d'audit à l'aveugle par un coéquipier.
Si plus de 4 des 40 fenêtres écartées par V3 montrent une personne ou un véhicule, le rappel de V3 est à revoir avant tout le reste.

**Étape 0 : corriger la mesure.**
- Pour chaque piste, délai entre sa première boîte et le début de sa première activité. Attendu : zéro, ce qui confirmerait que O4 est un oracle de début d'activité.
- Part des événements que O4 ne rappelle que grâce au début de piste d'un autre acteur.
- Ajouter deux mesures à chaque filtre : le délai entre le début de l'événement et la fin de la première fenêtre envoyée qui le chevauche, et un rappel strict (une fenêtre envoyée dans les 20 premières secondes de l'événement).
- Ventiler par durée d'événement, et mettre en tête les événements d'objet et les entrées et sorties.
- Pas de critère de réussite : cette étape fixe l'instrument de mesure.

**Étape 1 : la machine à états (votre filtre combiné).**
- Rejouer les états NOUVEAU, CONTINU et CHANGEMENT PERSISTANT sur le cache 384 px.
- Mesurer la part des fenêtres par état et le rappel strict de « NOUVEAU ou candidat de règle ».
- Critères, caméras calmes de test : rappel strict de 100 % sur les événements d'objet et les entrées et sorties, d'au moins 95 % sur l'ensemble, avec au plus 15 % des fenêtres en « NOUVEAU ou candidat ».
- Caméras chargées : pas de critère sur la part envoyée, déjà connue comme hors d'atteinte. Rapporter seulement.
- Cette étape évalue aussi le plan de repli : le filtre combiné à plein tarif.

**Étape 2 : géométrie des planches.**
- Distribution du nombre de cellules actives par fenêtre active, par caméra.
- Nombre de jetons par planche, calculé à partir des règles de tarification documentées.
- Couverture spatiale : part de la surface des boîtes d'acteurs annotés qui tombe dans les tuiles envoyées.
- Critères : couverture d'au moins 95 % ; coût simulé du petit modèle d'au plus 0,15 $/h sur caméra calme et 0,55 $/h sur caméra chargée, au prix supposé figé à l'avance.

**Étape 3 : les règles d'état.**
- Candidats par heure et par caméra pour le changement persistant et la présence prolongée.
- Rappel sur les événements d'objet de MEVA, avec le délai.
- Critères : au moins 90 % des événements d'objet reçoivent un candidat en moins de 60 s ; au plus 10 candidats par heure sur caméra calme et 30 sur caméra chargée.

**Étape 4 : un vrai détecteur, comme mesure seulement.**
- Faire tourner en local un détecteur de personnes avec suivi sur les 11 caméras.
- Mesurer son rappel sur les boîtes annotées par tranche de hauteur, et la part de fenêtres qu'un vrai déclencheur d'apparition enverrait.
- Cela clôt honnêtement votre alternative O4/O5 : plafond contre réalité.
- Critère d'adoption pour enrichir les règles : au moins 90 % de rappel sur les boîtes de 50 px et plus. Sinon, on reste au mouvement seul.

**Étape 5 : seuils du test payant.**
- Grille de sensibilité : coût total en fonction du prix du regard bon marché et du taux d'escalade.
- En déduire, et figer, les seuils du test payant ci-dessous.

**Passage au test payant** seulement si les étapes 1 à 3 atteignent leurs critères.

### 4.2 Le seul test payant

**Question.** Sur les mêmes fenêtres, le petit modèle sur planche signale-t-il ce que le modèle complet signale sur la vidéo, et combien de fenêtres escalade-t-il ?

**Échantillon, environ 600 fenêtres, tiré avec une graine figée.**
- 200 fenêtres actives de caméras calmes MEVA.
- 200 fenêtres de caméras chargées MEVA, dont G424 pour les petites personnes.
- 200 fenêtres CAVIAR, dont toutes celles qui contiennent une bagarre, une chute ou un sac abandonné. Je suppose que les vérités terrain CAVIAR sont disponibles en local, puisque votre prix par fenêtre y a été mesuré ; je n'ai pas lu ces fichiers.

**Coût.** 600 × (0,0015 + 0,0246), soit environ 15 $ [F].
Si des réponses du modèle complet existent déjà sur une partie de ces fenêtres, elles peuvent être réutilisées et le coût baisse.

**Critères, figés avant l'appel.**
1. Rappel : sur les fenêtres où le modèle complet alerte ou qui contiennent un événement de sécurité annoté, le petit modèle répond « doute » ou « alerte » dans au moins 95 % des cas. Avec environ 60 fenêtres positives l'intervalle sera large : la borne basse à 95 % doit dépasser 85 %.
2. Escalade : au plus 10 % des fenêtres chargées sans événement, au plus 5 % des fenêtres calmes actives.
3. Prix mesuré du regard bon marché : au plus 0,0015 $.
4. Latence : 95 % des réponses en moins de 4 s.

**Décision.**
- Les quatre critères sont atteints : construire l'hybride.
- Le critère 1 échoue : abandonner le petit modèle. Repli sur le filtre combiné à plein tarif pour les caméras calmes, et règles seules avec vérification d'alerte pour les caméras chargées.
- Seul le critère 2 échoue sur les caméras chargées : hybride sur les caméras calmes, règles seules sur les chargées.

## 5. Limites de ce document

- Tous les coûts de l'hybride sont des estimations à la main. Les prix du petit modèle sont cités de mémoire et à vérifier sur la grille actuelle.
- Le point 2.3.1 sur O4 est une déduction, pas une mesure.
- Je n'ai lu ni les résultats CAVIAR ni `MEVA_RESULTS.md`, `MEVA_THRESHOLD.md` et `master_analysis.md`. Une partie de ce que je propose y est peut-être déjà traitée ou réfutée.
- Rien ici ne couvre la nuit, faute de données.
